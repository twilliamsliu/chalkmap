#!/usr/bin/env python3
"""The climate normals of the Central Weather Administration's staffed stations, for the climate charts.

    python3 prep/stations.py NORMALS.json STATIONS.json OUT.json

NORMALS.json is C-B0027-001 (月平均-地面測站資料, data.gov.tw 9208): each station's monthly normals,
1991–2020. STATIONS.json is C-B0074-001 (測站基本資料): where each station is. Writes, for every station
with all twelve months of both, its id, name, place, height, mean temperature and rainfall by month.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def find(node, key: str):
    """The first value under `key` anywhere in a parsed JSON document."""
    if isinstance(node, dict):
        if key in node:
            return node[key]
        node = list(node.values())
    if isinstance(node, list):
        for value in node:
            found = find(value, key)
            if found is not None:
                return found
    return None


def monthly(statistics: dict, element: str, field: str) -> list | None:
    months = sorted(statistics.get(element, {}).get("monthly", []), key=lambda m: int(m["Month"]))
    try:
        values = [round(float(m[field]), 1) for m in months]
    except (KeyError, TypeError, ValueError):
        return None
    return values if len(values) == 12 else None


def main(normals: str, places: str, dst: str) -> None:
    where = {s["StationID"]: s for s in find(json.loads(Path(places).read_text(encoding="utf-8")), "station")}
    out = []
    for entry in find(json.loads(Path(normals).read_text(encoding="utf-8")), "location"):
        station, statistics = entry["station"], entry["stationObsStatistics"]
        temperature = monthly(statistics, "AirTemperature", "Mean")
        rain = monthly(statistics, "Precipitation", "Accumulation")
        place = where.get(station["StationID"])
        if not (temperature and rain and place):
            print("left out:", station["StationName"], bool(temperature), bool(rain), bool(place))
            continue
        period = statistics["AirTemperature"]["StationStartYear"], statistics["AirTemperature"]["StationEndYear"]
        out.append({"id": station["StationID"], "name": station["StationName"],
                    "lon": float(place["StationLongitude"]), "lat": float(place["StationLatitude"]),
                    "height": float(place["StationAltitude"]), "period": [int(period[0]), int(period[1])],
                    "temperature": temperature, "rain": rain})
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    Path(dst).write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(out), "stations;", "periods", sorted({tuple(s["period"]) for s in out}))


if __name__ == "__main__":
    main(*sys.argv[1:4])
