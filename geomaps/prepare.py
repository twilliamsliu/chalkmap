"""Layers cut to the map's area ahead of drawing, and kept so the next drawing is quick.

Clipping rivers or contours to a county takes the engine seconds; drawing what is already cut takes
a fraction of one. Each prepared file is named by a hash of what it was made from.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path

from . import catalog, climate, contours, graticule, labels, outlines, paths, relief, tm
from .engine import cmd, gp, run, stage
from .geojson_io import read_features, replaced

CACHE_VERSION = 7                             # raise when the way a prepared file is made changes
STAGE_CLIMATE = "準備氣候圖（這個範圍第一次用，會久一點）"
STAGE_RELIEF = "準備地形暈渲（這個範圍第一次用，會久一點）"
STAGE_OVERLAYS = "準備交通與其他圖層（這個範圍第一次用，會久一點）"
STAGE_CONTOURS, STAGE_RIVERS = "準備等高線資料（這個範圍第一次用，會久一點）", "準備河川資料（這個範圍第一次用，會久一點）"
CONTOUR_MARGIN = 0.01                         # degrees read beyond the area, so lines reach its edge


def _stamp(source: Path) -> list:
    """What changes when a source file is replaced, so files prepared from the old one are not reused.

    An installed copy's own sources never change under it, and their times do not survive being packed:
    there the name, the size and the program's version stand for the file, so what was prepared when it was
    built is found again, and nothing prepared by an earlier version (whose data may have differed) is. A
    data set the user added is written on this computer, so its time says when it was replaced.
    """
    stat = source.stat()
    shipped = catalog.PATHS.installed and catalog.PACKS_FOLDER not in source.parents
    return [source.name, stat.st_size, catalog.VERSION] if shipped else [source.name, stat.st_mtime_ns, stat.st_size]


# The prepared files made from each added data set (`geomaps.packs`), by the first part of their names.
KINDS_OF_PART = {paths.ELEVATION_AT[0]: ("contours", "raw_contours", "relief"), paths.CHANNELS_AT[0]: ("channels",),
                 paths.TRIBUTARIES_AT[0]: ("tributaries",), paths.FAULTS_AT[0]: (f"overlay_{Path(paths.FAULTS_AT[1]).stem}",)}


def forget(parts: list) -> int:
    """Removes the prepared files made from these parts of the added data sets, once they are replaced or
    removed: they would never be found again, and the contours of a whole island are large. Gives how many."""
    kinds = {kind for part in parts for kind in KINDS_OF_PART.get(part, ())}
    if not kinds or not catalog.CACHE.exists():
        return 0
    gone = 0
    for file in [*catalog.CACHE.glob("*.geojson"), *catalog.CACHE.glob("relief_*.*")]:
        if file.name.rsplit("_", 1)[0] in kinds:
            file.unlink(missing_ok=True)
            gone += 1
    return gone


def _path(kind: str, sources: list, *parts, suffix: str = ".geojson") -> Path:
    """Where the prepared file is, or is to be written: the one that came with the application if there is one."""
    key = [CACHE_VERSION, [_stamp(s) for s in sources], *parts]
    digest = hashlib.sha1(json.dumps(key, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    name = f"{kind}_{digest}{suffix}"
    shipped = catalog.PATHS.prepared
    if shipped and (shipped / name).exists():
        return shipped / name
    catalog.CACHE.mkdir(parents=True, exist_ok=True)
    return catalog.CACHE / name


def _own(path: Path) -> Path:
    """Where this copy writes the file of that name itself: never among those that came with the application."""
    catalog.CACHE.mkdir(parents=True, exist_ok=True)
    return catalog.CACHE / path.name


def _draft(path: Path) -> Path:
    """Where a file is written before it takes its real name, so a half-written one is never reused."""
    # Named for this thread too: two requests preparing the same file must not take each other's draft away.
    draft = path.with_name(f"draft_{os.getpid()}_{threading.get_ident()}_{path.name}")
    draft.unlink(missing_ok=True)             # the engine refuses to export over a file
    return draft


def _written(path: Path):
    """The draft to write `path` through (`geojson_io.replaced`), named for this thread."""
    return replaced(path, _draft(path))


def _write(path: Path, collection: dict) -> None:
    with _written(path) as draft:
        draft.write_text(json.dumps(collection, ensure_ascii=False), encoding="utf-8")


def _cut(source: Path, area_file: Path, draft: Path) -> list:
    """The engine's commands that cut `source` to the area and export what is left to `draft`."""
    return [*gp("clip", input=source.stem, clip=area_file.stem, output="cut"),
            *cmd("share.exportLayer", {"layer": "cut", "path": str(draft)})]


def _polygons_tm(area_file: Path) -> list:
    """The area's polygons, each a list of rings, in TM metres."""
    return [[[tm.from_lon_lat(x, y) for x, y, *_ in ring] for ring in polygon] for f in features_of(area_file)
            for polygon in (f["geometry"]["coordinates"] if f["geometry"]["type"] == "MultiPolygon" else [f["geometry"]["coordinates"]])]


def area(cat: catalog.Catalog, counties: list, regions: list) -> Path:
    """The selected counties' polygons in the selected regions."""
    path = _path("area", [catalog.COUNTIES_FILE], counties, regions)
    if not path.exists():
        _write(path, {"type": "FeatureCollection", "features": cat.select(counties, regions)})
    return path


def town_area(cat: catalog.Catalog, counties: list, regions: list) -> Path:
    """The townships of the selected counties in the selected regions."""
    path = _path("towns", [catalog.TOWNS_FILE], counties, regions)
    if not path.exists():
        _write(path, {"type": "FeatureCollection", "features": cat.select_towns(counties, regions)})
    return path


def world(countries: catalog.World, continents: list) -> Path:
    """The countries of the chosen continents."""
    path = _path("world", [catalog.WORLD_FILE], continents)
    if not path.exists():
        _write(path, {"type": "FeatureCollection", "features": countries.select(continents)})
    return path


def graticule_lines(step: int, middle: float) -> Path:
    """Latitude and longitude lines for a world map centred on `middle`."""
    path = _path("graticule", [], step, middle)
    if not path.exists():
        _write(path, graticule.collection(step, middle))
    return path


def name_points(source: Path, features: list, fields: tuple, visible: tuple, *selection, gap: float = 0.0,
                centre: float | None = None) -> Path:
    """Points for the names of `features` (read from `source`) that keep them inside the visible rectangle.

    Any named layer uses this: `fields` are the properties to carry, `selection` whatever chose the features.
    """
    rect = [round(v, 4) for v in visible]
    path = _path("names", [source], fields, rect, gap, centre, *selection)
    if not path.exists():
        placed = features if centre is None else labels.recentre(features, centre)   # a world map centred off Greenwich
        _write(path, labels.label_points(placed, tuple(rect), fields, gap))
    return path


def county_outlines(area_file: Path, level: str = "county") -> Path:
    """The area's counties (or townships) as thinned-out rings, for the page to tell which one the pointer is
    over (see `outlines`)."""
    source = catalog.TOWNS_FILE if level == "town" else catalog.COUNTIES_FILE
    path = _path("outlines", [source], area_file.name, outlines.TOLERANCE, outlines.VERSION, level)
    if not path.exists():
        _write(path, {"counties": outlines.simplified(features_of(area_file), field=catalog.NAME_FIELD[level])})
    return path


def user_file(layer: dict) -> Path:
    """One of the user's own layers (`userdata`) as a GeoJSON file the engine reads, named by what it holds."""
    text = json.dumps(layer["geojson"], ensure_ascii=False, sort_keys=True)
    # By its id as well: two layers of the same features (one file added twice) are two layers for the engine.
    path = _path("file", [], layer["id"], hashlib.sha1(text.encode()).hexdigest())
    if not path.exists():
        with _written(path) as draft:
            draft.write_text(text, encoding="utf-8")
    return path


def relabelled(area_file: Path, texts: dict, field: str) -> Path:
    """The area with each feature's LABEL replaced by texts[its `field`]: words written on the map in place of names."""
    path = _path("labelled", [], area_file.name, texts, field)
    if not path.exists():
        collection = json.loads(area_file.read_text(encoding="utf-8"))
        features = [{**f, "properties": {**f["properties"], "LABEL": texts.get(f["properties"][field], "")}} for f in collection["features"]]
        _write(path, {**collection, "features": features})
    return path


features_of = read_features


def clipped_contours(area_file: Path, bounds: list, interval: int, extra: list) -> Path:
    """Contours inside the area's polygons. Traced here, then cut to the outline by the engine."""
    # The window traced comes from `bounds`, which two recipes with the same area file can differ in.
    path = _path("contours", [catalog.ELEVATION_FILE], area_file.name, bounds, interval, extra)
    if path.exists():
        return path
    stage(STAGE_CONTOURS)
    margin = [bounds[0] - CONTOUR_MARGIN, bounds[1] - CONTOUR_MARGIN, bounds[2] + CONTOUR_MARGIN, bounds[3] + CONTOUR_MARGIN]
    raw = path.with_name(f"raw_{path.name}")
    _write(raw, contours.contours(catalog.ELEVATION_FILE, margin, interval, extra))
    try:
        stage(STAGE_CONTOURS)                  # tracing cannot be stopped midway: called off meanwhile, it ends here
        with _written(path) as draft:
            run([area_file, raw], _cut(raw, area_file, draft))
    finally:
        raw.unlink(missing_ok=True)
    return path


def clipped_rivers(area_file: Path) -> tuple:
    """River channels (polygons, one per river name) and tributaries (lines) inside the area."""
    source_c, source_t = catalog.RIVER_CHANNELS_FILE, catalog.RIVER_TRIBUTARIES_FILE
    channels = _path("channels", [source_c], area_file.name)
    tributaries = _path("tributaries", [source_t], area_file.name)
    if channels.exists() and tributaries.exists():
        return channels, tributaries
    channels, tributaries = _own(channels), _own(tributaries)     # one of the pair missing: both are made here
    if channels.exists() and tributaries.exists():
        return channels, tributaries
    stage(STAGE_RIVERS)
    draft_c, draft_t = _draft(channels), _draft(tributaries)
    try:
        run([area_file, source_c, source_t], [
            *gp("clip", input=source_c.stem, clip=area_file.stem, output="pieces"),
            # A river is hundreds of polygons in the source; merged by name it is one feature, labelled once.
            *gp("dissolve", input="pieces", field="RIVER_NAME", output="merged"),
            *cmd("share.exportLayer", {"layer": "merged", "path": str(draft_c)}),
            *gp("clip", input=source_t.stem, clip=area_file.stem, output="lines"),
            *cmd("share.exportLayer", {"layer": "lines", "path": str(draft_t)})])
        os.replace(draft_c, channels)
        os.replace(draft_t, tributaries)
    finally:
        draft_c.unlink(missing_ok=True)
        draft_t.unlink(missing_ok=True)
    return channels, tributaries


def clipped_overlay(name: str, area_file: Path) -> Path:
    """One of the overlays' files (catalog.OVERLAYS) cut to the area."""
    source = catalog.overlay_file(name)
    path = _path(f"overlay_{source.stem}", [source], area_file.name)
    if path.exists():
        return path
    stage(STAGE_OVERLAYS)
    with _written(path) as draft:
        run([area_file, source], _cut(source, area_file, draft))
    return path


# How long this computer took to make relief windows lately, as (cells, seconds), for the page to say how long a finer
# one would take (`relief_rate`). Only windows of a million cells or more: a small one is mostly the same fixed start,
# and its rate would make a large one look far slower than it is.
_relief_samples: list = []
RELIEF_SAMPLES_KEPT = 5
RELIEF_SAMPLE_CELLS = 1_000_000


def relief_window(area_file: Path, bounds: list, step: int) -> Path:
    """The heights of the area's box, every `step`-th sample (`relief.steps`) and blank outside the area, as a
    GeoTIFF the engine shades: see `relief`."""
    path = _path("relief", [catalog.ELEVATION_FILE], area_file.name, bounds, step, relief.VERSION, suffix=".tif")
    if path.exists():
        return path
    stage(STAGE_RELIEF)
    began = time.monotonic()
    grid = contours.read_window(catalog.ELEVATION_FILE, bounds, step)
    relief.mask(grid, _polygons_tm(area_file))
    with _written(path) as draft:
        relief.write(grid, draft)
    made = grid.width * grid.height
    if made >= RELIEF_SAMPLE_CELLS:
        _relief_samples[:] = [*_relief_samples, (made, time.monotonic() - began)][-RELIEF_SAMPLES_KEPT:]
    return path


def relief_rate() -> float | None:
    """Seconds a million cells of relief take here, from the largest window made lately (the nearest to a large one
    asked about), or None before one of a million cells or more."""
    if not _relief_samples:
        return None
    made, seconds = max(_relief_samples)
    return seconds / (made / 1e6)


def climate_window(area_file: Path, bounds: list, element: str, colours: list) -> Path:
    """The area coloured by a climate normal's classes (see `climate`), as an RGB GeoTIFF."""
    _, _, breaks, _ = catalog.CLIMATE[element]
    path = _path("climate", [catalog.CLIMATE_FILE], area_file.name, bounds, element, colours, climate.VERSION, suffix=".tif")
    if path.exists():
        return path
    stage(STAGE_CLIMATE)
    rows, corner = climate.picture(climate.normals(catalog.CLIMATE_FILE), catalog.CLIMATE_INDEX[element], breaks, colours, bounds,
                                   _polygons_tm(area_file))
    with _written(path) as draft:
        climate.write(rows, corner, draft)
    return path


def river_names(channels: Path) -> list:
    """The names of the rivers in a prepared channels file, sorted."""
    return sorted({f["properties"].get("RIVER_NAME") or "" for f in features_of(channels)} - {""})
