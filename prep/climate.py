#!/usr/bin/env python3
"""Climate normals on TCCIP's 5 km grid: the mean annual temperature and the mean annual rainfall of 1991–2020.

    python3 prep/climate.py FOLDER OUT.json

FOLDER holds `temp/` and `rain/`, one CSV per county as NCDR's open data API serves them for data sets 130307
(網格化觀測溫度月資料) and 130309 (網格化觀測雨量月資料): CityName, YY, MM, WGS84_Lon, WGS84_Lat and the
month's value. A cell on a county border is in both counties' files; it is counted once. A normal is kept
only for a cell with every month of the thirty years.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

FIRST, LAST = 1991, 2020                      # the World Meteorological Organization's current normal period
MONTHS = (LAST - FIRST + 1) * 12


def monthly(folder: Path, value: str) -> dict:
    """{(lon, lat): {(year, month): value}} of every county's file in `folder`, within the period."""
    cells: dict = {}
    for file in sorted(folder.glob("*.csv")):
        with open(file, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                year, month = int(row["YY"]), int(row["MM"])
                if not FIRST <= year <= LAST or not math.isfinite(float(row[value] or "nan")):
                    continue                  # outside the period, or no value ("NaN")
                key = (round(float(row["WGS84_Lon"]), 3), round(float(row["WGS84_Lat"]), 3))
                cells.setdefault(key, {})[(year, month)] = float(row[value])
    return cells


def normals(folder: Path) -> list:
    temperature, rain = monthly(folder / "temp", "TempValue"), monthly(folder / "rain", "RainValue")
    out = []
    for key in sorted({*temperature, *rain}):
        t, r = temperature.get(key, {}), rain.get(key, {})
        mean_t = round(sum(t.values()) / MONTHS, 1) if len(t) == MONTHS else None
        annual_r = round(sum(r.values()) / (LAST - FIRST + 1)) if len(r) == MONTHS else None
        if mean_t is not None or annual_r is not None:
            out.append([key[0], key[1], mean_t, annual_r])
    return out


def main(folder: str, dst: str) -> None:
    cells = normals(Path(folder))
    lons = sorted({c[0] for c in cells})
    step = round(min(b - a for a, b in zip(lons, lons[1:])), 3)
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    Path(dst).write_text(json.dumps({"period": [FIRST, LAST], "step": step, "cells": cells}, separators=(",", ":")), encoding="utf-8")
    temps = [c[2] for c in cells if c[2] is not None]
    rains = [c[3] for c in cells if c[3] is not None]
    print(f"{len(cells)} cells, step {step}; temperature {min(temps)}–{max(temps)} °C over {len(temps)}; "
          f"rain {min(rains)}–{max(rains)} mm over {len(rains)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
