"""The active faults, as the agency's own fault GIS system serves them, made into the file the overlay draws.

The source is `fault_4326_v2.json`, the layer file of 經濟部地質調查及礦業管理中心's 臺灣活動斷層 GIS 查詢系統:
the 2021 active fault map, 36 faults, in longitude and latitude. Its 2025 revision dropped the first and
second classes and moved no fault, so the class is left out here. Each trace is kept as it was seen
(PatternTyp 觀察) or inferred and concealed (推測或隱伏): KIND `fault` and `fault_inferred`, one feature
for each fault and kind, named, its points rounded to 6 places.

No licence clearly covers redistributing the layer, and the agency's system offers no download of it, so
this version neither carries it nor takes it (`geomaps.packs.WITHHELD_PACKS`). The conversion is kept for the
day the agency publishes the lines; prep/faults.py makes the same file from the command line.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

PLACES = 6
OBSERVED = "觀察"
NAME, PATTERN = "FAULT_NAME", "PatternTyp"
LINES = ("LineString", "MultiLineString")
AROUND_TAIWAN = (116.0, 20.0, 124.0, 27.0)       # longitude and latitude: west, south, east, north


class NotFaults(ValueError):
    """The file is not the agency's active fault layer, or not all of it can be read."""


def kind_of(pattern: str) -> str:
    return "fault" if pattern.endswith(OBSERVED) else "fault_inferred"


def name_of(raw: str) -> str:
    """大茅埔- 雙冬斷層 → 大茅埔-雙冬斷層."""
    return "".join(raw.split())


def _features(collection: object) -> list:
    features = collection.get("features") if isinstance(collection, dict) else None
    return features if isinstance(features, list) else []


def _is_fault(feature: object) -> bool:
    """A line feature with the two properties only the fault layer has."""
    if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict) or not isinstance(feature.get("geometry"), dict):
        return False
    props = feature["properties"]
    return isinstance(props.get(NAME), str) and isinstance(props.get(PATTERN), str) and feature["geometry"].get("type") in LINES


def is_fault_layer(collection: object) -> bool:
    """Whether a GeoJSON object is the fault layer: its features are lines named by FAULT_NAME and PatternTyp."""
    return any(_is_fault(feature) for feature in _features(collection))


def _point(position: object) -> list:
    if not isinstance(position, list) or len(position) < 2:
        raise NotFaults("a point is not a position")
    x, y = position[0], position[1]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (x, y)):
        raise NotFaults("a position is not two numbers")
    west, south, east, north = AROUND_TAIWAN
    if not (west <= x <= east and south <= y <= north):
        raise NotFaults("a point is not in longitude and latitude around Taiwan")
    return [round(x, PLACES), round(y, PLACES)]


def _lines(geometry: dict) -> list:
    coordinates = geometry.get("coordinates")
    lines = coordinates if geometry["type"] == "MultiLineString" else [coordinates]
    if not isinstance(lines, list) or not all(isinstance(line, list) and len(line) >= 2 for line in lines):
        raise NotFaults("a line has fewer than two points")
    return [[_point(position) for position in line] for line in lines]


def convert(collection: object) -> dict:
    """The overlay's FeatureCollection from the agency's layer. Raises NotFaults when it is not that layer,
    or a feature of it is not a named line of points in longitude and latitude."""
    if not is_fault_layer(collection):
        raise NotFaults("not the active fault layer")
    groups: dict = {}
    for feature in _features(collection):
        if not _is_fault(feature):
            raise NotFaults("a feature is not a named fault line")
        props = feature["properties"]
        key = (kind_of(props[PATTERN]), name_of(props[NAME]))
        groups.setdefault(key, []).extend(_lines(feature["geometry"]))
    out = [{"type": "Feature", "properties": {"KIND": kind, "NAME": name}, "geometry": {"type": "MultiLineString", "coordinates": parts}}
           for (kind, name), parts in sorted(groups.items())]
    return {"type": "FeatureCollection", "features": out}


def write(collection: dict, path: Path) -> None:
    """The overlay's file, compact, as the program has always written it."""
    path.write_text(json.dumps(collection, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def counts(collection: dict) -> tuple:
    """(features, faults, faults with traces seen) of a converted collection."""
    keys = [(f["properties"]["KIND"], f["properties"]["NAME"]) for f in collection["features"]]
    return len(keys), len({name for _, name in keys}), sum(kind == "fault" for kind, _ in keys)
