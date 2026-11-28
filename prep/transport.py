#!/usr/bin/env python3
"""The roads and railways the program carries: NLSC's national and provincial road centre lines, and its
railway, high-speed rail, metro and light rail lines and stations, as one file of lines and one of stations.

    python3 prep/transport.py FOLDER OUT_FOLDER

FOLDER holds the engine's GeoJSON export (longitude and latitude) of each shapefile, named as
`data/work/transport/` has them. Writes `transport_lines.geojson` and `transport_stations.geojson` into
OUT_FOLDER (`data/work/overlays/`, where the program reads them), each feature with KIND (the key of its
layer in `geomaps.catalog.OVERLAYS`) and NAME. Lines are thinned to about 3 m.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geomaps import topology                                   # noqa: E402

TOLERANCE = 0.00003                           # degrees, about 3 metres
PLACES = 6                                    # decimals kept of a coordinate: about 0.1 m
# The road classes of data set 73232: 國道 main lines, 快速公路, 省道 (in towns and out of them). The 國道's
# ramps and service areas (HU) are left out: at any scale a sheet is printed they only blur the junctions.
ROAD_KINDS = {"HW": "highway", "1E": "expressway", "1W": "provincial", "1U": "provincial"}
OPEN = "0"                                    # STATUS of a line in service (a number once exported); 1 is closed or not yet built
NOT_METRO = ("貓空纜車",)                      # a gondola, filed with the metro
STATION_PREFIXES = ("阿里山林業鐵路", "臺鐵", "台灣高鐵", "臺灣高鐵", "桃園機場捷運", "臺北捷運", "新北捷運", "臺中捷運", "高雄捷運",
                    "安坑輕軌", "淡海輕軌", "環狀輕軌")


def features(folder: Path, name: str) -> list:
    return json.loads((folder / f"{name}.geojson").read_text(encoding="utf-8"))["features"]


def thinned(geometry: dict) -> dict:
    lines = geometry["coordinates"] if geometry["type"] == "MultiLineString" else [geometry["coordinates"]]
    kept = [[[round(x, PLACES), round(y, PLACES)] for x, y, *_ in topology.douglas_peucker([tuple(p) for p in line], TOLERANCE)]
            for line in lines]
    kept = [line for line in kept if len(line) >= 2]
    return {"type": "MultiLineString", "coordinates": kept}


def line(kind: str, name: str, geometry: dict) -> dict:
    return {"type": "Feature", "properties": {"KIND": kind, "NAME": name}, "geometry": thinned(geometry)}


def station_name(full: str) -> str:
    """臺鐵新竹車站 → 新竹, 臺北捷運菜寮站_O14 → 菜寮, 高鐵左營站 → 左營."""
    name = full.split("_")[0]
    for prefix in STATION_PREFIXES:
        name = name.removeprefix(prefix)
    for prefix in ("安坑輕軌", "淡海輕軌", "環狀輕軌", "高鐵"):
        name = name.removeprefix(prefix)
    return re.sub(r"(車站|站)(\(.*\))?$", r"\2", name).removesuffix("高鐵") or full


def lines(folder: Path) -> list:
    out = []
    for f in features(folder, "roads_73232"):
        p = f["properties"]
        if p["ROADCLASS1"] in ROAD_KINDS:
            out.append(line(ROAD_KINDS[p["ROADCLASS1"]], p["ROADNUM"], f["geometry"]))
    for f in features(folder, "rail_73220"):
        if str(f["properties"]["STATUS"]) == OPEN:
            out.append(line("railway", f["properties"]["RAILNAME"], f["geometry"]))
    for f in features(folder, "hsr_73221"):
        if f["properties"]["HSNAME"] == "台灣高速鐵路":          # not the depots' sidings
            out.append(line("hsr", "臺灣高鐵", f["geometry"]))
    for f in features(folder, "mrt_73222"):
        p = f["properties"]
        if str(p["STATUS"]) == OPEN and p["MRTCODE"] not in NOT_METRO:
            out.append(line("metro", f"{p['MRTSYS']}{p['MRTCODE']}", f["geometry"]))
    for f in features(folder, "lrt_73229"):
        p = f["properties"]
        if str(p["STATUS"]) == OPEN:
            out.append(line("metro", f"{p['LRTSYS']}{p['LRTCODE']}", f["geometry"]))
    return merged([f for f in out if f["geometry"]["coordinates"]])


def merged(found: list) -> list:
    """One feature per kind and name, holding all its pieces: the files come as tens of thousands of short pieces."""
    groups: dict = {}
    for f in found:
        key = (f["properties"]["KIND"], f["properties"]["NAME"])
        groups.setdefault(key, []).extend(f["geometry"]["coordinates"])
    return [{"type": "Feature", "properties": {"KIND": kind, "NAME": name}, "geometry": {"type": "MultiLineString", "coordinates": parts}}
            for (kind, name), parts in groups.items()]


def stations(folder: Path) -> list:
    found = []
    sources = [("railway", "rail_stations_73226"), ("hsr", "hsr_stations_73225"), ("metro", "mrt_stations_73233"),
               ("metro", "lrt_stations_73230")]
    for kind, name in sources:
        for f in features(folder, name):
            full = f["properties"]["MARKNAME1"]
            if "出入口" in full or full.startswith(NOT_METRO):
                continue
            x, y = f["geometry"]["coordinates"][:2]
            found.append({"type": "Feature", "properties": {"KIND": kind, "NAME": station_name(full)},
                          "geometry": {"type": "Point", "coordinates": [round(x, PLACES), round(y, PLACES)]}})
    return found


def write(path: Path, collected: list) -> None:
    path.write_text(json.dumps({"type": "FeatureCollection", "features": collected}, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf-8")


def main(folder: str, out: str) -> None:
    source, target = Path(folder), Path(out)
    drawn, stops = lines(source), stations(source)
    write(target / "transport_lines.geojson", drawn)
    write(target / "transport_stations.geojson", stops)
    kinds = {}
    for f in drawn + stops:
        kinds[f["geometry"]["type"][:5], f["properties"]["KIND"]] = kinds.get((f["geometry"]["type"][:5], f["properties"]["KIND"]), 0) + 1
    print(kinds)


if __name__ == "__main__":
    main(*sys.argv[1:3])
