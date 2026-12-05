#!/usr/bin/env python3
"""Chalkmap data packs: the data sets the program does not come with, put in one file each for a user to install.

    python3 packaging/build_packs.py [--out DIST]

A pack is a zip of the agency's own files, every byte as the agency serves them, with a note of where they come
from and under what terms. Nothing in it is made by this program: installing a pack is adding the agency's download
(geomaps/packs.py reads it as it would the agency's zips), and the edition is told by the files' checksums, so a pack
installs as the edition the program knows or not at all. The build stops unless that is so.

Only data sets whose terms allow passing them on are packed: the rivers (the Water Resources Agency's reply, case
11511017, in DATA-SOURCES.md). The elevation model is left to the agency's own download.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import zipfile
from pathlib import Path

import build_mac as mac
from build_mac import REPO, WORKSPACE

sys.path.insert(0, str(REPO))
from geomaps import packs                              # noqa: E402

PACK_NAME = "chalkmap-pack-{pack}-{edition}.zip"       # the edition as the program says it, in digits: 2020.10
NOTE_NAME = "說明與授權.md"
FIXED_TIME = (2020, 10, 1, 0, 0, 0)                   # every member's time: the same pack from the same files, byte for byte

RIVERS_NOTE = """# Chalkmap 河川圖資包（{edition}）

給「Chalkmap 地理出圖」安裝的河川圖資：打開程式的「圖資管理」，把這個 zip 拖進去（不用解壓縮）。

## 內容

經濟部水利署的兩份開放資料，檔案**原樣未修改**，只是放進同一個 zip：

- `riverpoly/`：經濟部水利署 [2020] [河川河道，檔案日期 2020 年 10 月]（政府資料開放平臺資料集 {channels}）
- `riverlin/`：經濟部水利署 [2020] [河川支流，檔案日期 2020 年 10 月]（政府資料開放平臺資料集 {tributaries}）

檔案日期 2020 年 10 月：機關沒有標示版次，也沒有標示資料的調查年度；這是機關所提供檔案上的日期，不是河道現況的年份。

## 授權

此開放資料依政府資料開放授權條款 (Open Government Data License) 進行公眾釋出，使用者於遵守本條款各項規定之前提下，得利用之。
政府資料開放授權條款：https://data.gov.tw/license

兩份資料集在平臺上標示為「政府資料開放授權條款－第 1 版」，但資料集說明另外寫著「用以提供各政府機關及受政府機關委託計畫之
民間機構、團體或學術單位使用」。Chalkmap 的作者於 2026 年 11 月 16 日去函詢問，經濟部水利署於 2026 年 11 月 27 日回覆
（案件編號 11511017）：這兩項圖資都依「政府資料開放授權條款－第 1 版」開放，不限目的、時間及地域。

經濟部水利署並未認可、推薦或背書 Chalkmap。圖資內容以機關公布的原始資料為準；中央管河川的範圍以經濟部公告為準。
"""


def _edition_digits(label: str) -> str:
    """"2020 年 10 月檔" -> "2020.10"."""
    digits = [part for part in label.replace("年", " ").replace("月", " ").split() if part.isdigit()]
    return ".".join(digits)


def build_rivers(out: Path, sources: list = mac.RIVER_SOURCES) -> Path:
    missing = [str(source) for source in sources if not source.is_file()]
    if missing:
        sys.exit("missing the agency's river zips:\n  " + "\n  ".join(missing))
    channels, tributaries = packs.PARTS["river-channels"], packs.PARTS["river-tributaries"]
    edition = next(iter(channels.known.values()))
    target = out / PACK_NAME.format(pack="rivers", edition=_edition_digits(edition))
    target.unlink(missing_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as pack:
        note = zipfile.ZipInfo(NOTE_NAME, FIXED_TIME)
        note.compress_type = zipfile.ZIP_DEFLATED
        pack.writestr(note, RIVERS_NOTE.format(edition=edition, channels=channels.number, tributaries=tributaries.number))
        for source in sources:
            with zipfile.ZipFile(source) as agency:
                for member in agency.infolist():
                    if member.is_dir():
                        continue
                    copied = zipfile.ZipInfo(member.filename, FIXED_TIME)
                    copied.compress_type = zipfile.ZIP_DEFLATED
                    pack.writestr(copied, agency.read(member))
    check(target, "rivers")
    return target


def check(pack: Path, pack_id: str) -> None:
    """Installs the pack into an empty folder as the program would; stops unless every part goes in as a known edition."""
    with tempfile.TemporaryDirectory(prefix="chalkmap-pack-check-") as folder:
        outcome = packs.add([pack], Path(folder), lambda what: None, "build")
        added = {entry["part"]: entry["verified"] for entry in outcome.added}
        if outcome.problems or outcome.unverified or set(added) != set(packs.PACKS[pack_id].parts) or not all(added.values()):
            pack.unlink(missing_ok=True)
            sys.exit(f"{pack.name} does not install as the edition the program knows: {outcome.as_json()}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=WORKSPACE / "dist")
    out = parser.parse_args().out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sys.stdout.write(f"{build_rivers(out)}\n")


if __name__ == "__main__":
    main()
