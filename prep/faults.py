#!/usr/bin/env python3
"""The 36 active faults, as the agency's own fault GIS system draws them, for the overlay of the same name.

    python3 prep/faults.py FAULTS.geojson OUT.geojson

FAULTS.geojson is `fault_4326_v2.json` of 經濟部地質調查及礦業管理中心's 臺灣活動斷層 GIS 查詢系統
(https://faultgis.gsmma.gov.tw/gis/create_geojson/fault_4326_v2.json), in longitude and latitude: the 2021
active fault map. The conversion is `geomaps.faults`, the same one the program uses when a teacher adds
the file (圖資管理): the program does not carry the faults, so OUT is for looking at, not for the bundle.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geomaps import faults                                    # noqa: E402


def main(src: str, dst: str) -> None:
    collection = faults.convert(json.loads(Path(src).read_text(encoding="utf-8")))
    faults.write(collection, Path(dst))
    features, names, seen = faults.counts(collection)
    print(f"{features} features, {names} faults: {seen} with seen traces")


if __name__ == "__main__":
    main(*sys.argv[1:3])
