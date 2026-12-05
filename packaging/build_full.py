#!/usr/bin/env python3
"""The full download: the program's zip with the data packs beside it, for whoever would rather download once.

    python3 packaging/build_full.py PROGRAM.zip PACK.zip [PACK.zip ...] [--out DIST]

Every member of the program's zip goes in as it is, its attributes with it (the Mac application's links stay
links), and the packs go in a folder of their own with a note: after unpacking, the user drags them into 圖資管理,
which installs them in the user's own folder. Nothing in the program is changed; the packs stay the user's to remove.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

PACKS_FOLDER = "Chalkmap 圖資包"
NOTE_NAME = "先讀我.txt"
FIXED_TIME = (2020, 10, 1, 0, 0, 0)
NOTE = """這個資料夾裡是 Chalkmap 的圖資包，程式本身不含這些圖資。

安裝：打開 Chalkmap，到「圖資管理」，把這裡的 zip 拖進去（不用解壓縮）。
裝好之後，這些 zip 可以刪掉：圖資已經放進你自己的資料夾，之後在「圖資管理」可以更新或移除。

每個圖資包裡都有一份「說明與授權.md」，寫著資料的來源與授權。
"""


def full_name(program: Path) -> str:
    """chalkmap-0.19.0-mac-arm64.zip -> chalkmap-0.19.0-mac-arm64-full.zip"""
    return f"{program.stem}-full.zip"


def build(program: Path, packs: list, out: Path) -> Path:
    missing = [str(path) for path in (program, *packs) if not path.is_file()]
    if missing:
        sys.exit("missing:\n  " + "\n  ".join(missing))
    target = out / full_name(program)
    target.unlink(missing_ok=True)
    with zipfile.ZipFile(program) as source, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as full:
        for member in source.infolist():
            full.writestr(member, source.read(member), compress_type=member.compress_type)   # its attributes too
        note = zipfile.ZipInfo(f"{PACKS_FOLDER}/{NOTE_NAME}", FIXED_TIME)
        note.compress_type = zipfile.ZIP_DEFLATED
        full.writestr(note, NOTE)
        for pack in packs:
            info = zipfile.ZipInfo(f"{PACKS_FOLDER}/{pack.name}", FIXED_TIME)
            info.compress_type = zipfile.ZIP_STORED                   # a zip already
            full.writestr(info, pack.read_bytes())
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("program", type=Path)
    parser.add_argument("packs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    out = (args.out or args.program.parent).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sys.stdout.write(f"{build(args.program.resolve(), [p.resolve() for p in args.packs], out)}\n")


if __name__ == "__main__":
    main()
