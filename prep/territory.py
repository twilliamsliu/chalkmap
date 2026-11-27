#!/usr/bin/env python3
"""Split county multipolygons into territory regions so a map can show or hide each one.

    python3 prep/territory.py COUNTIES.geojson POPULATION.csv OUT.geojson

Reads the GeoJSON exported from the NLSC county shapefile and
the county population table (COUNTYNAME, population, density, and the aging index and dependency ratio
when it has them); writes one feature per (county, region) with the figures joined.
"""
import csv
import json
import sys
from pathlib import Path

REGION_MAIN = "臺灣本島"
FIGURES = ("aging", "dependency")             # carried when the population table has them
# What a region's polygons are labelled with on the map; the county name when a region is not listed.
# Dongsha and Nansha belong to Kaohsiung and Diaoyutai to Yilan, but the county name on a remote
# islet reads as a mistake, so those get the place name.
# Regions that carry their county's number on a numbered fill-in map; a county's remote islets do not.
NUMBERED_REGIONS = {REGION_MAIN, "澎湖", "金門", "馬祖"}
REGION_LABELS = {"東沙群島": "東沙島", "南沙群島": "太平島", "釣魚臺列嶼": "釣魚臺列嶼", "烏坵": "烏坵"}
# Regions too small to see on a map of the whole territory, with the point that marks each.
MARKERS = {"東沙群島": ("東沙島", [116.721, 20.703]), "南沙群島": ("太平島", [114.365, 10.376]),
           "釣魚臺列嶼": ("釣魚臺列嶼", [123.476, 25.743]), "烏坵": ("烏坵", [119.461, 24.989])}


def region_of(county: str, lon: float, lat: float) -> str:
    """Classify one polygon part by its county and centre."""
    if lat < 15:
        return "南沙群島"
    if lon < 118 and lat < 22:
        return "東沙群島"
    if lon > 123:
        return "釣魚臺列嶼"
    if county == "金門縣":
        return "烏坵" if lon > 119 else "金門"
    if county == "連江縣":
        return "馬祖"
    if county == "澎湖縣":
        return "澎湖"
    return REGION_MAIN


def centre(ring: list) -> tuple:
    xs = [c[0] for c in ring]
    ys = [c[1] for c in ring]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def split(features: list, stats: dict) -> list:
    out = []
    for feature in features:
        geom = feature["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        county = feature["properties"]["COUNTYNAME"]
        groups: dict = {}
        for poly in polys:
            groups.setdefault(region_of(county, *centre(poly[0])), []).append(poly)
        for region, parts in groups.items():
            number = str(stats[county]["number"]) if region in NUMBERED_REGIONS else ""
            props = {"COUNTYNAME": county, "REGION": region, "LABEL": REGION_LABELS.get(region, county),
                     "NUM": number, **{k: v for k, v in stats[county].items() if k != "number"}}
            out.append({"type": "Feature", "properties": props,
                        "geometry": {"type": "MultiPolygon", "coordinates": parts}})
    return out


def markers() -> dict:
    features = [{"type": "Feature", "properties": {"NAME": name, "REGION": region},
                 "geometry": {"type": "Point", "coordinates": point}}
                for region, (name, point) in MARKERS.items()]
    return {"type": "FeatureCollection", "features": features}


def main(src: str, table: str, dst: str) -> None:
    with open(table, encoding="utf-8") as f:
        stats = {r["COUNTYNAME"]: {"number": i, "population": int(r["population"]), "density": float(r["density"]),
                                   **{k: float(r[k]) for k in FIGURES if r.get(k)}}
                 for i, r in enumerate(csv.DictReader(f), start=1)}   # numbered in the table's order
    features = json.loads(Path(src).read_text(encoding="utf-8"))["features"]
    missing = sorted({f["properties"]["COUNTYNAME"] for f in features} - stats.keys())
    if missing:
        sys.exit(f"no population row for: {', '.join(missing)}")
    result = split(features, stats)
    Path(dst).write_text(json.dumps({"type": "FeatureCollection", "features": result}, ensure_ascii=False),
                         encoding="utf-8")
    Path(dst).with_name("island_markers.geojson").write_text(json.dumps(markers(), ensure_ascii=False),
                                                             encoding="utf-8")
    for f in result:
        print(f["properties"]["COUNTYNAME"], f["properties"]["REGION"], len(f["geometry"]["coordinates"]))


if __name__ == "__main__":
    main(*sys.argv[1:4])
