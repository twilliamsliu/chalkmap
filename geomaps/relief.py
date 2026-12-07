"""Shaded relief: the heights of a map's area, thinned as for the contours, written as a small GeoTIFF the
engine shades and lays over the land. The user's 20 m elevation model is far too large for the engine to
read whole (about 190 million cells); the window cut here is at most `contours.MAX_CELLS`.
"""
from __future__ import annotations

import math
import struct
from array import array
from pathlib import Path

from . import contours, elevation, tm

VERSION = 3                                   # raise when the window is made otherwise
MISSING = elevation.MISSING                   # sea and gaps, said to the engine as GDAL's no-data tag
TAG_NODATA, TAG_PIXEL_SCALE, TAG_TIEPOINT, TAG_GEOKEYS = 42113, 33550, 33922, 34735
ASCII, SHORT_TYPE, DOUBLE = 2, 3, 12
# GeoTIFF keys: version 1.1.0, 4 keys; a projected model, pixels as areas, EPSG:3826, metres.
GEOKEYS = (1, 1, 0, 4, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, tm.EPSG, 3076, 0, 1, 9001)


# How the land is lit and shaded (recipe "relief"). The light comes from the north-west by default, as maps have it:
# lit from below, valleys read as ridges.
LIGHTS = {"nw": 315, "n": 360, "w": 270, "ne": 45}          # where the light comes from -> azimuth, degrees
# How strong the shading is: the sun's height (lower casts longer, darker shade) and how much more or less the
# shading lets the map under it through (percentage points on the colour's own, translate.RELIEF_SEE_THROUGH).
STRENGTHS = {"light": (55, 15), "normal": (45, 0), "strong": (35, -15)}
EXAGGERATIONS = [1, 2, 3, 5]                                # how many times the heights are stretched
DETAILS = ["auto", "fast", "fine"]
PIXEL = 20.0                                                # metres between the elevation model's samples
# The most cells ever shaded at once: about 1 GB of memory while the window is made. Finer than that is thinned.
SAFE_CELLS = 50_000_000


def cells(bounds: list, step: int) -> int:
    """How many cells the area's box (degrees) has, taking every `step`-th sample."""
    west, south = tm.from_lon_lat(bounds[0], bounds[1])
    east, north = tm.from_lon_lat(bounds[2], bounds[3])
    size = PIXEL * step
    return max(1, math.ceil((east - west) / size)) * max(1, math.ceil((north - south) / size))


def steps(bounds: list, ground: float) -> dict:
    """Every how many samples to take, for each detail: "auto", as fine as the output shows (`ground`: metres of land
    a pixel of the output covers), so a preview is quick and an export as fine as paper can show; "fast", at most
    `contours.MAX_CELLS` cells, as before; "fine", the model's own 20 m. None finer than SAFE_CELLS allows."""
    safe = max(1, math.ceil(math.sqrt(cells(bounds, 1) / SAFE_CELLS)))
    auto = max(safe, math.floor(ground / PIXEL) or 1)
    return {"auto": auto, "fast": max(auto, contours.step_for(bounds)), "fine": safe}


def heights(grid: contours.Grid) -> list:
    """The grid's rows from the north, as whole metres, missing samples as MISSING."""
    rows = []
    for row in range(grid.height - 1, -1, -1):              # the grid runs south to north; a TIFF north to south
        base = row * grid.width
        rows.append(array("h", [MISSING if v <= contours.TIFF_NODATA_BELOW else max(-32000, min(32000, math.floor(v + 0.5)))
                                for v in grid.z[base:base + grid.width]]))
    return rows


def tiff(width: int, rows: list, west: float = 0.0, north: float = 0.0, cell: float = 1.0, samples: int = 1,
         bits: int = 16, signed: bool = True, nodata: int | None = MISSING) -> bytes:
    """An uncompressed GeoTIFF of these rows (bytes, or arrays of samples), one strip each: in TWD97 TM2
    (EPSG:3826) with its north-west corner at (`west`, `north`) and square cells of `cell` metres. One sample
    a cell is a grey or height; three are red, green and blue. `nodata` is said in GDAL's tag."""
    height, row_bytes = len(rows), width * samples * bits // 8
    extra = [  # tag, type, count, packed values: each written after the pixels, its entry pointing at it
        (TAG_PIXEL_SCALE, DOUBLE, 3, struct.pack("<3d", cell, cell, 0.0)),
        (TAG_TIEPOINT, DOUBLE, 6, struct.pack("<6d", 0.0, 0.0, 0.0, west, north, 0.0)),
        (TAG_GEOKEYS, SHORT_TYPE, len(GEOKEYS), struct.pack(f"<{len(GEOKEYS)}H", *GEOKEYS)),
    ]
    if nodata is not None:
        extra.append((TAG_NODATA, ASCII, len(f"{nodata}") + 1, f"{nodata}\x00".encode("ascii")))
    if samples > 1:
        extra.append((elevation.TAG_BITS, elevation.SHORT, samples, struct.pack(f"<{samples}H", *([bits] * samples))))
    pixels_at = 8
    at = pixels_at + row_bytes * height
    pad = at % 2                               # what follows the pixels starts on a word boundary, as TIFF asks
    at += pad
    offsets_at, at = at, at + 4 * height
    sizes_at, at = at, at + 4 * height
    blocks, placed = [], []
    for tag, kind, count, data in extra:
        if kind == ASCII and len(data) <= 4:       # a value of four bytes or fewer is kept in the entry itself
            placed.append((tag, kind, count, int.from_bytes(data.ljust(4, b"\x00"), "little")))
            continue
        placed.append((tag, kind, count, at))
        padded = data + b"\x00" * (len(data) % 2)
        blocks.append(padded)
        at += len(padded)
    tags = [(elevation.TAG_WIDTH, elevation.LONG, 1, width), (elevation.TAG_HEIGHT, elevation.LONG, 1, height),
            *([(elevation.TAG_BITS, elevation.SHORT, 1, bits)] if samples == 1 else []),
            (elevation.TAG_COMPRESSION, elevation.SHORT, 1, 1), (elevation.TAG_PHOTOMETRIC, elevation.SHORT, 1, 1 if samples == 1 else 2),
            (elevation.TAG_STRIP_OFFSETS, elevation.LONG, height, offsets_at if height > 1 else pixels_at),
            (elevation.TAG_SAMPLES, elevation.SHORT, 1, samples), (elevation.TAG_ROWS_PER_STRIP, elevation.LONG, 1, 1),
            (elevation.TAG_STRIP_BYTES, elevation.LONG, height, sizes_at if height > 1 else row_bytes),
            *([(elevation.TAG_SAMPLE_FORMAT, elevation.SHORT, 1, elevation.SIGNED_SAMPLES)] if signed else []), *placed]
    tags.sort()
    head = b"II*\x00" + struct.pack("<I", at)
    pixels = b"".join(row if isinstance(row, (bytes, bytearray)) else row.tobytes() for row in rows)
    offsets = struct.pack(f"<{height}I", *(pixels_at + row_bytes * n for n in range(height)))
    sizes = struct.pack(f"<{height}I", *([row_bytes] * height))
    entries = b"".join(struct.pack("<HHII", *tag) for tag in tags)
    return head + pixels + b"\x00" * pad + offsets + sizes + b"".join(blocks) + struct.pack("<H", len(tags)) + entries + b"\x00" * 4


def inside(width: int, height: int, x0: float, y0: float, cell: float, polygons: list) -> list:
    """For each row from the south, which cells' centres lie inside the polygons (each a list of rings in TM2
    metres, the first its outline and the rest its holes). Each polygon is filled row by row between the edges
    that cross it, apart from the others: a county inside another (新竹市 in the hole of 新竹縣) is inside."""
    crossings: list = [{} for _ in range(height)]
    for index, polygon in enumerate(polygons):
        for ring in polygon:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                if y1 == y2:
                    continue
                low, high = (y1, y2) if y1 < y2 else (y2, y1)
                first = max(0, math.ceil((low - y0) / cell))
                last = min(height - 1, math.ceil((high - y0) / cell) - 1)
                for row in range(first, last + 1):
                    y = y0 + row * cell
                    crossings[row].setdefault(index, []).append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    rows = []
    for by_polygon in crossings:
        filled = array("b", [0]) * width
        for xs in by_polygon.values():
            xs.sort()
            for start, end in zip(xs[::2], xs[1::2]):
                for col in range(max(0, math.ceil((start - x0) / cell)), min(width - 1, math.floor((end - x0) / cell)) + 1):
                    filled[col] = 1
        rows.append(filled)
    return rows


def mask(grid: contours.Grid, polygons: list) -> None:
    """Marks missing every cell of the grid whose centre lies outside the polygons (see `inside`), so the
    shading stops at the area's edge."""
    from . import engine                                    # here: engine imports what imports this module
    for row, filled in enumerate(inside(grid.width, grid.height, grid.x0, grid.y0, grid.cell, polygons)):
        if row % contours.CHECK_EVERY_ROWS == 0:
            engine.checkpoint()
        base = row * grid.width
        for col in range(grid.width):
            if not filled[col]:
                grid.z[base + col] = contours.NODATA


def write(grid: contours.Grid, path: Path) -> None:
    """The grid as `path` (.tif). Its place is in its own tags: given a .tfw beside it instead, the engine puts
    a window that does not fill the view kilometres off."""
    north = grid.y0 + (grid.height - 0.5) * grid.cell      # the north-west corner: half a cell beyond the centre
    path.write_bytes(tiff(grid.width, heights(grid), grid.x0 - grid.cell / 2, north, grid.cell))
