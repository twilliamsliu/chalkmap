#!/usr/bin/env python3
"""The 36 active faults, as the agency's own fault GIS system draws them, for the overlay of the same name.

    python3 prep/faults.py FAULTS.geojson OUT.geojson

FAULTS.geojson is `fault_4326_v2.json` of 經濟部地質調查及礦業管理中心's 臺灣活動斷層 GIS 查詢系統
(https://faultgis.gsmma.gov.tw/gis/create_geojson/fault_4326_v2.json), in longitude and latitude: the 2021
active fault map. Its 2025 revision dropped the first and second classes and moved no fault, so the class
is left out here. Each trace is kept as it was seen (PatternTyp 觀察) or inferred and concealed (推測或隱伏):
KIND `fault` and `fault_inferred`, one feature for each fault and kind, named.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PLACES = 6
OBSERVED = "觀察"


def kind_of(pattern: str) -> str:
    return "fault" if pattern.endswith(OBSERVED) else "fault_inferred"


def name_of(raw: str) -> str:
    """大茅埔- 雙冬斷層 → 大茅埔-雙冬斷層."""
    return "".join(raw.split())


def main(src: str, dst: str) -> None:
    groups: dict = {}
    for feature in json.loads(Path(src).read_text(encoding="utf-8"))["features"]:
        props, geometry = feature["properties"], feature["geometry"]
        lines = geometry["coordinates"] if geometry["type"] == "MultiLineString" else [geometry["coordinates"]]
        key = (kind_of(props["PatternTyp"]), name_of(props["FAULT_NAME"]))
        groups.setdefault(key, []).extend([[round(x, PLACES), round(y, PLACES)] for x, y, *_ in line] for line in lines)
    out = [{"type": "Feature", "properties": {"KIND": kind, "NAME": name}, "geometry": {"type": "MultiLineString", "coordinates": parts}}
           for (kind, name), parts in sorted(groups.items())]
    Path(dst).write_text(json.dumps({"type": "FeatureCollection", "features": out}, ensure_ascii=False, separators=(",", ":")),
                         encoding="utf-8")
    names = {name for _, name in groups}
    print(f"{len(out)} features, {len(names)} faults: {sum(k == 'fault' for k, _ in groups)} with seen traces")


if __name__ == "__main__":
    main(*sys.argv[1:3])
