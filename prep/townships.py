#!/usr/bin/env python3
"""The townships (鄉鎮市區), split by region like the counties, thinned, with their figures joined on.

    python3 prep/townships.py TOWNS.geojson VILLAGES.csv DENSITY.csv OUT.geojson

TOWNS.geojson is the NLSC township shapefile (data set 7441) as the engine exports it; VILLAGES.csv the
household registration office's population by village and single year of age (77132), joined by the
first eight digits of its area code, which are the township's TOWNCODE; DENSITY.csv the same office's
township land area and density table (8410), joined by the county and township name. Both tables must
be for the same month's end. Writes one feature per (township, region).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geomaps import topology                                   # noqa: E402
from prep.territory import REGION_LABELS, region_of, centre   # noqa: E402

TOLERANCE = 0.00005                           # degrees, about 5 metres: 0.05 mm on a sheet at 1:100,000
SMALLEST = 1e-9                               # square degrees, about 10 square metres: rocks, not islands
CHILD_AGES, OLD_AGE = range(0, 15), 65


def age_groups(header: list, row: list) -> tuple:
    """(under 15, 15 to 64, 65 and over) of one village's row."""
    young = working = old = 0
    for name, value in zip(header, row):
        if "歲" not in name or not value.strip().isdigit():
            continue
        age = int(name.split("歲")[0])
        if age in CHILD_AGES:
            young += int(value)
        elif age >= OLD_AGE:
            old += int(value)
        else:
            working += int(value)
    return young, working, old


def township_ages(path: str) -> dict:
    """For each TOWNCODE: [population, under 15, 15 to 64, 65 and over], summed over its villages."""
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    header, totals, months = rows[0], {}, set()
    for row in rows[1:]:
        if not row[1][:1].isdigit():          # the second header line, in English
            continue
        months.add(row[0])
        young, working, old = age_groups(header, row)
        sums = totals.setdefault(row[1][:8], [0, 0, 0, 0])
        for index, value in enumerate((int(row[5]), young, working, old)):
            sums[index] += value
    if len(months) != 1:
        sys.exit(f"the village table holds more than one month: {sorted(months)}")
    return totals


def township_areas(path: str) -> dict:
    """For each county and township name: (population, land area in km²) of the density table."""
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))[2:]        # two header lines, in English and in Chinese
    return {row[1].strip(): (int(row[2]), float(row[3])) for row in rows if row[2].strip().isdigit()}


def figures(ages: list, area: float) -> dict:
    population, young, working, old = ages
    return {"population": population, "area": area, "density": round(population / area, 1),
            "aging": round(old / young * 100, 1) if young else None,
            "dependency": round((young + old) / working * 100, 1) if working else None}


def split(features: list, ages: dict, areas: dict) -> list:
    out = []
    for feature in features:
        props = feature["properties"]
        county, town, code = props["COUNTYNAME"], props["TOWNNAME"], props["TOWNCODE"]
        name = county + town
        if code not in ages or name not in areas:
            sys.exit(f"no figures for {name} ({code})")
        if ages[code][0] != areas[name][0]:
            sys.exit(f"{name}: the two tables differ on the population ({ages[code][0]} and {areas[name][0]})")
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        groups: dict = {}
        for polygon in polygons:
            groups.setdefault(region_of(county, *centre(polygon[0])), []).append(polygon)
        for region, parts in groups.items():
            out.append({"type": "Feature",
                        "properties": {"TOWNCODE": code, "COUNTYNAME": county, "TOWNNAME": town, "NAME": name,
                                       "REGION": region, "LABEL": REGION_LABELS.get(region, town),
                                       **figures(ages[code], areas[name][1])},
                        "geometry": {"type": "MultiPolygon", "coordinates": parts}})
    return out


def main(towns: str, villages: str, density: str, dst: str) -> None:
    features = json.loads(Path(towns).read_text(encoding="utf-8"))["features"]
    result = topology.simplify(split(features, township_ages(villages), township_areas(density)), TOLERANCE, SMALLEST)
    result.sort(key=lambda f: (f["properties"]["TOWNCODE"], f["properties"]["REGION"]))
    Path(dst).write_text(json.dumps({"type": "FeatureCollection", "features": result}, ensure_ascii=False,
                                    separators=(",", ":")), encoding="utf-8")
    points = sum(len(r) for f in result for p in f["geometry"]["coordinates"] for r in p)
    print(f"{len(result)} features, {len({f['properties']['TOWNCODE'] for f in result})} townships, {points} points")


if __name__ == "__main__":
    main(*sys.argv[1:5])
