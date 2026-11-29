#!/usr/bin/env python3
"""Registered factories in production, counted by township and county and by industry, for the figure 工廠家數.

    python3 prep/factories.py FACTORIES.zip TOWNS.geojson COUNTIES.geojson OUT.json

FACTORIES.zip is 經濟部產業發展署's 登記工廠名錄 (data.gov.tw 6569): one row a factory. Only two of its columns
are read, 工廠市鎮鄉村里 (the county, township and village) and 產業類別 (its industries, two-digit codes of the
manufacturing divisions, one or more). Nothing else of a factory is kept: the list names each factory's
person in charge, and the program carries only the counts. A factory listed under several industries is
counted once in each, and once in the total.

TOWNS and COUNTIES are the program's own (prep/townships.py, prep/territory.py): the names counts are joined to.
Writes {"period", "industries": {code: name}, "towns": {NAME: {"total", code: n}}, "counties": {...},
"unmatched": n}. Places that match no township are counted and reported, never dropped unsaid.
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geomaps.geojson_io import read_features          # noqa: E402

INDUSTRY = re.compile(r"(\d{2})([^\d]+)")
# Counties and townships by their names before the 2010 and 2014 mergers, and a few renamed since.
OLD_COUNTIES = {"臺北縣": "新北市", "桃園縣": "桃園市", "臺中縣": "臺中市", "臺南縣": "臺南市", "高雄縣": "高雄市"}
RENAMED = {"高雄市三民鄉": "高雄市那瑪夏區", "苗栗縣頭份鎮": "苗栗縣頭份市", "彰化縣員林鎮": "彰化縣員林市"}
# The divisions' names where the list gives none, or cuts one short (中華民國行業標準分類 第 12 次修訂).
DIVISIONS = {"34": "產業用機械設備維修及安裝業"}


def plain(text: str) -> str:
    return re.sub(r"\s", "", text).replace("台", "臺")


def matcher(names: list):
    """A function from a place's text to the township it is in, by the longest full name it starts with, or None."""
    by_length = sorted(names, key=len, reverse=True)

    def match(place: str) -> str | None:
        text = plain(place)
        for old, new in OLD_COUNTIES.items():
            if text.startswith(old):
                text = new + re.sub(r"^(.+?)[鄉鎮市](?=.)", r"\1區", text[len(old):], count=1)
                break
        for old, new in RENAMED.items():
            if text.startswith(old):
                text = new + text[len(old):]
        return next((name for name in by_length if text.startswith(name)), None)
    return match


def main(src: str, towns: str, counties: str, dst: str) -> None:
    town_features = read_features(towns)
    town_names = sorted({f["properties"]["NAME"] for f in town_features})
    county_of = {f["properties"]["NAME"]: f["properties"]["COUNTYNAME"] for f in town_features}
    county_names = sorted({f["properties"]["COUNTYNAME"] for f in read_features(counties)})
    match = matcher(town_names)
    industries: dict = {}
    by_town: dict = {name: {"total": 0} for name in town_names}
    unmatched, examples = 0, []
    with zipfile.ZipFile(src) as archive:
        member = archive.namelist()[0]
        period = Path(member).stem                       # 11510: the year and month of the list (ROC)
        rows = csv.reader(io.TextIOWrapper(archive.open(member), encoding="utf-8-sig"))
        header = next(rows)
        place_at, kinds_at = header.index("工廠市鎮鄉村里"), header.index("產業類別")
        for row in rows:
            town = match(row[place_at])
            if town is None:
                unmatched += 1
                if len(examples) < 10:
                    examples.append(row[place_at])
                continue
            counts = by_town[town]
            counts["total"] += 1
            for code, name in dict(INDUSTRY.findall(row[kinds_at])).items():
                industries.setdefault(code, DIVISIONS.get(code) or name.strip().rstrip("、") or code)
                counts[code] = counts.get(code, 0) + 1
    by_county = {name: {"total": 0} for name in county_names}
    for town, counts in by_town.items():
        sums = by_county[county_of[town]]
        for key, value in counts.items():
            sums[key] = sums.get(key, 0) + value
    out = {"period": period, "industries": dict(sorted(industries.items())), "towns": by_town, "counties": by_county, "unmatched": unmatched}
    Path(dst).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    total = sum(c["total"] for c in by_town.values())
    print(f"{total} factories in {sum(1 for c in by_town.values() if c['total'])} townships; {len(industries)} industries; "
          f"{unmatched} unmatched, e.g. {examples}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
