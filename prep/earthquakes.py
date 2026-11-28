#!/usr/bin/env python3
"""The epicentres of earthquakes of magnitude 5 and over since 1990, from the Central Weather Administration's
catalogue, for the overlay of the same name.

    python3 prep/earthquakes.py CATALOGUE.zip OUT.geojson

CATALOGUE.zip is E-A0073-002 (地震目錄, data.gov.tw 97095): one XML file a year, every earthquake of local
magnitude 3 and over around Taiwan. Writes the epicentres of magnitude 5 and over, KIND by the magnitude's band
(earthquake, quake_m6, quake_m7: the overlay and the two it brings along), with the magnitude, the depth in kilometres and the date.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

SMALLEST = 5.0
TAG = re.compile(r"^\{[^}]*\}")


def band(magnitude: float) -> str:
    return "quake_m7" if magnitude >= 7 else "quake_m6" if magnitude >= 6 else "earthquake"


def records(data: bytes):
    root = ElementTree.fromstring(data)
    for node in root.iter():
        if TAG.sub("", node.tag) != "EarthquakeInfo":
            continue
        fields = {TAG.sub("", child.tag): (child.text or "").strip() for child in node}
        yield fields


def main(src: str, dst: str) -> None:
    features, years = [], set()
    with zipfile.ZipFile(src) as archive:
        for name in sorted(archive.namelist()):
            if not name.endswith(".xml"):
                continue
            for r in records(archive.read(name)):
                magnitude = float(r["LocalMagnitude"])
                if magnitude < SMALLEST:
                    continue
                years.add(r["OriginTime"][:4])
                features.append({"type": "Feature",
                                 "properties": {"KIND": band(magnitude), "M": magnitude, "DEPTH": float(r["FocalDepth"]),
                                                "DATE": r["OriginTime"][:10]},
                                 "geometry": {"type": "Point", "coordinates": [float(r["EpicenterLongitude"]), float(r["EpicenterLatitude"])]}})
    features.sort(key=lambda f: f["properties"]["M"])          # the largest drawn last, on top
    Path(dst).write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")),
                         encoding="utf-8")
    counts = {k: sum(f["properties"]["KIND"] == k for f in features) for k in ("earthquake", "quake_m6", "quake_m7")}
    print(f"{len(features)} epicentres, {min(years)}–{max(years)}: {counts}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
