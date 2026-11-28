#!/usr/bin/env python3
"""The protected areas and the hazard zones the program carries, as overlays (geomaps.catalog.OVERLAYS).

    python3 prep/nature.py FOLDER OUT_FOLDER

FOLDER is `data/work/nature/`: the engine's GeoJSON export (longitude and latitude) of each agency file, and
of each national park dissolved into one outline (`park_*.geojson`, see DATA-SOURCES.md). Writes into
OUT_FOLDER (`data/work/overlays/`) `nature_areas.geojson`, `hazard_areas.geojson` and `hazard_lines.geojson`,
each feature with KIND (the key of its overlay) and NAME. Thinned to about 3 m.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geomaps import topology                                   # noqa: E402

TOLERANCE = 0.00003                           # degrees, about 3 metres
SMALLEST = 1e-10                              # square degrees, about one square metre
PLACES = 6
# The national parks, by the file of each one's outline, the land and sea of 台江 being two.
PARKS = {"yangmingshan": "陽明山國家公園", "shei-pa_1": "雪霸國家公園", "taroko": "太魯閣國家公園", "yushan": "玉山國家公園",
         "taijiang-land": "台江國家公園", "taijiang-sea": "台江國家公園", "kenting": "墾丁國家公園", "kinmen": "金門國家公園",
         "dongsha": "東沙環礁國家公園", "south-penghu": "澎湖南方四島國家公園", "shoushan": "壽山國家自然公園"}
# Other areas: (file, KIND, the property naming each).
AREAS = [("reserves_9933_1152", "reserve", "NAME"), ("protected_24914_1151", "reserve", "NAME"),
         ("refuges_25540_1141", "wildlife", "Name"), ("habitats_9932_1151", "wildlife", "Name"),
         ("wetlands_25659_1150109", "wetland", "TITLE")]
HAZARD_AREAS = [("landslides_176527", "landslide", "Name"), ("debris_areas_176526", "debris_area", "Debrisno")]
HAZARD_LINES = [("debris_streams_176524", "debris_stream", "Debrisno")]


def features(folder: Path, name: str) -> list:
    return json.loads((folder / f"{name}.geojson").read_text(encoding="utf-8"))["features"]


def polygons(geometry: dict) -> list:
    return geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]


def area(kind: str, name: str, parts: list) -> dict:
    return {"type": "Feature", "properties": {"KIND": kind, "NAME": name}, "geometry": {"type": "MultiPolygon", "coordinates": parts}}


def rounded(collected: list) -> list:
    def point(p):
        return [round(p[0], PLACES), round(p[1], PLACES)]
    for f in collected:
        g = f["geometry"]
        if g["type"] == "MultiPolygon":
            g["coordinates"] = [[[point(p) for p in ring] for ring in poly] for poly in g["coordinates"]]
        else:
            g["coordinates"] = [[point(p) for p in line] for line in g["coordinates"]]
    return collected


def nature_areas(folder: Path) -> list:
    parks: dict = {}
    for file, name in PARKS.items():
        for f in features(folder, f"park_{file}"):
            parks.setdefault(name, []).extend(polygons(f["geometry"]))
    out = [area("national_park", name, parts) for name, parts in parks.items()]
    for file, kind, field in AREAS:
        out += [area(kind, f["properties"].get(field) or "", polygons(f["geometry"])) for f in features(folder, file)]
    return out


def hazard_areas(folder: Path) -> list:
    return [area(kind, str(f["properties"].get(field) or ""), polygons(f["geometry"]))
            for file, kind, field in HAZARD_AREAS for f in features(folder, file)]


def hazard_lines(folder: Path) -> list:
    out = []
    for file, kind, field in HAZARD_LINES:
        for f in features(folder, file):
            g = f["geometry"]
            lines = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
            thinned = [[list(p) for p in topology.douglas_peucker([tuple(q[:2]) for q in line], TOLERANCE)] for line in lines]
            out.append({"type": "Feature", "properties": {"KIND": kind, "NAME": str(f["properties"].get(field) or "")},
                        "geometry": {"type": "MultiLineString", "coordinates": [line for line in thinned if len(line) >= 2]}})
    return out


def thinned_areas(collected: list) -> list:
    """Each kind thinned apart: areas of one kind may share borders (the debris flows' neighbouring fans), not across kinds."""
    kinds = dict.fromkeys(f["properties"]["KIND"] for f in collected)
    return [f for kind in kinds
            for f in topology.simplify([g for g in collected if g["properties"]["KIND"] == kind], TOLERANCE, SMALLEST)]


def write(path: Path, collected: list) -> None:
    path.write_text(json.dumps({"type": "FeatureCollection", "features": rounded(collected)}, ensure_ascii=False,
                               separators=(",", ":")), encoding="utf-8")
    counts: dict = {}
    for f in collected:
        counts[f["properties"]["KIND"]] = counts.get(f["properties"]["KIND"], 0) + 1
    print(path.name, path.stat().st_size, counts)


def main(folder: str, out: str) -> None:
    source, target = Path(folder), Path(out)
    write(target / "nature_areas.geojson", thinned_areas(nature_areas(source)))
    write(target / "hazard_areas.geojson", thinned_areas(hazard_areas(source)))
    write(target / "hazard_lines.geojson", hazard_lines(source))


if __name__ == "__main__":
    main(*sys.argv[1:3])
