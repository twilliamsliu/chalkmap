#!/usr/bin/env python3
"""Prepares the world's countries for drawing: Natural Earth shapes with Traditional Chinese names.

    python3 prep/world.py NE_COUNTRIES.geojson MOFA_NAMES.csv OUT.geojson

Names come from the Ministry of Foreign Affairs' table where a country's English name matches, and
from Natural Earth's NAME_ZHT field otherwise. Natural Earth's Chinese names are community-sourced
and uneven, so the report at the end says which countries fell back to them.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

CONTINENTS = {"Asia": "亞洲", "Europe": "歐洲", "Africa": "非洲", "North America": "北美洲", "South America": "南美洲",
              "Oceania": "大洋洲", "Antarctica": "南極洲", "Seven seas (open ocean)": "大洋島嶼"}
# Names fixed by hand: where the table's or Natural Earth's name is not what a Taiwan classroom uses.
NAME_OVERRIDES = {"TWN": "臺灣", "CHN": "中國", "KOR": "南韓", "PRK": "北韓", "USA": "美國", "GBR": "英國"}
UNNAMED = {"KAS"}                             # Siachen Glacier: a disputed patch, not a place a map names
ENGLISH_FIELDS = ("NAME", "NAME_LONG", "ADMIN", "FORMAL_EN", "SOVEREIGNT")
ALTERNATIVES = "、"                            # the table lists alternative English names with this between them


def official_names(table: Path) -> dict:
    """English name (lower case) to the table's short Chinese name."""
    names: dict = {}
    with open(table, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            chinese = (row.get("中文國名簡稱") or "").split(ALTERNATIVES)[0].strip()    # "澳大利亞、澳洲": the first
            for field in ("英文國名簡稱", "英文正式國名"):
                for english in (row.get(field) or "").split(ALTERNATIVES):
                    if english.strip() and chinese:
                        names.setdefault(english.strip().casefold(), chinese)
    return names


def chinese_name(properties: dict, official: dict) -> tuple:
    """(name, where it came from) for one country."""
    code = properties["ADM0_A3"]
    if code in NAME_OVERRIDES:
        return NAME_OVERRIDES[code], "override"
    if properties["TYPE"] in ("Sovereign country", "Country"):      # dependencies share their sovereign's English name
        for field in ENGLISH_FIELDS[:4]:
            found = official.get((properties.get(field) or "").casefold())
            if found:
                return found, "mofa"
    return properties.get("NAME_ZHT") or properties["NAME"], "natural-earth"


def main(countries: str, table: str, out: str) -> None:
    official = official_names(Path(table))
    features, sources = [], {"override": [], "mofa": [], "natural-earth": []}
    for feature in json.loads(Path(countries).read_text(encoding="utf-8"))["features"]:
        p = feature["properties"]
        name, source = chinese_name(p, official)
        if p["ADM0_A3"] in UNNAMED:
            name, p = "", {**p, "NAME_LONG": ""}
        sources[source].append(f"{p['NAME']}={name}")
        features.append({"type": "Feature", "geometry": feature["geometry"], "properties": {
            "ISO": p["ADM0_A3"], "NAME_EN": p["NAME_LONG"], "NAME_ZH": name,
            "CONTINENT": CONTINENTS[p["CONTINENT"]], "KIND": p["TYPE"]}})
    Path(out).write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")
    sys.stdout.write(f"{len(features)} countries and territories\n")
    for source, names in sources.items():
        sys.stdout.write(f"{source}: {len(names)}\n")
    sys.stdout.write("named from Natural Earth (check these): " + "、".join(sources["natural-earth"]) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
