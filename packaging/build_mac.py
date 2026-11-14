#!/usr/bin/env python3
"""Builds the Mac application: one folder a teacher can double-click, with everything inside.

    python3 packaging/build_mac.py --python PATH/TO/python [--out DIST]

`--python` is an unpacked relocatable CPython (python-build-standalone, `install_only_stripped`),
whose `bin/python3` runs wherever the folder is put. The engine, fonts and data come from the
workspace this repo sits in. Nothing is downloaded and nothing built here is run.

The application is not signed. The first time it is opened macOS asks the user to allow it.
"""
from __future__ import annotations

import argparse
import plistlib
import shutil
import stat
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKSPACE = REPO.parent
APP_NAME, BUNDLE_ID = "地理出圖", "tw.geo-teacher-maps.editor"
MINIMUM_MACOS = "11.0"
ENGINE = WORKSPACE / "tools/rustgis-cli-0.6.0-macos-aarch64"
FONTS = WORKSPACE / "fonts/src"
FONT_FOLDERS = ["noto-sans-tc", "noto-serif-tc", "lxgw-wenkai-tc", "jf-openhuninn", "iansui"]
WORK = WORKSPACE / "data/work"
# Source under data/work, and where it goes under Resources/data. Matches geomaps.paths.
DATA = {
    "territory/county_regions.geojson": "territory", "world/countries.geojson": "world",
    "dem/taiwan/dem_20m.tif": "dem", "dem/taiwan/dem_20m.tfw": "dem",
    **{f"rivers/{stem}.{ext}": "rivers" for stem in ("riverpoly", "riverlin") for ext in ("shp", "shx", "dbf", "prj", "cpg")},
}
# Parts of the Python runtime the editor never imports: its test suite, Tk, IDLE, pip, C headers.
PYTHON_UNUSED = ["include", "share", "bin/idle3", "bin/idle3.13", "bin/pip", "bin/pip3", "bin/pip3.13", "bin/pydoc3",
                 "bin/pydoc3.13", "bin/python3-config", "bin/python3.13-config", "lib/python3.13/test",
                 "lib/python3.13/idlelib", "lib/python3.13/tkinter", "lib/python3.13/turtledemo",
                 "lib/python3.13/ensurepip", "lib/python3.13/site-packages/pip", "lib/python3.13/config-3.13-darwin",
                 "lib/tcl9.0", "lib/tk9.0", "lib/tcl8.6", "lib/tk8.6", "lib/itcl4.3.2", "lib/thread3.0.1", "lib/pkgconfig"]
FONT_SUFFIXES, LICENCE_NAMES = {".otf", ".ttf"}, {"LICENSE", "OFL.txt"}

LAUNCHER = """#!/bin/bash
# Starts the editor's local server with the bundled Python and opens it in the browser.
RESOURCES="$(cd "$(dirname "$0")/../Resources" && pwd)"
export GEOMAPS_RESOURCES="$RESOURCES"
# The user has just chosen to open this application. Its helper programs arrived in the same download
# and carry the same "downloaded" mark, which would stop each of them separately; clear it for this
# application's own files. This fails harmlessly when the application is run from a read-only place.
xattr -dr com.apple.quarantine "$RESOURCES/.." 2>/dev/null || true
exec "$RESOURCES/python/bin/python3" -I "$RESOURCES/app/editor/server.py" --open
"""

NOTICE = """# 地理出圖 {version}

這個應用程式包含下列元件與圖資。授權全文在同一個資料夾裡。

## 程式

| 元件 | 授權 | 來源 |
|---|---|---|
| RustGIS 命令列工具 0.6.0（出圖引擎） | Apache-2.0 | https://github.com/opengeos/RustGIS |
| CPython {python}（執行環境） | PSF-2.0 | https://github.com/astral-sh/python-build-standalone |

## 字型（皆為 SIL Open Font License 1.1）

思源黑體（Noto Sans TC）、思源宋體（Noto Serif TC）、霞鶩文楷（LXGW WenKai TC）、粉圓（jf open 粉圓）、芫荽（Iansui）。

## 圖資

| 圖資 | 提供機關／來源 | 授權 |
|---|---|---|
| 直轄市、縣市界線（2025 年 3 月版） | 內政部國土測繪中心 | 政府資料開放授權條款－第 1 版 |
| 土地面積、人口數、人口密度（2024 年底） | 內政部、國家發展委員會 | 政府資料開放授權條款－第 1 版 |
| 20 公尺網格數值地形模型 | 內政部地政司 | 政府資料開放授權條款－第 1 版 |
| 河川河道、河川支流 | 經濟部水利署 | 政府資料開放授權條款－第 1 版 |
| 地區與國家中英文名稱對照表 | 外交部 | 政府資料開放授權條款－第 1 版 |
| 世界各國國界（1:50m，5.1.2 版） | Natural Earth | 公有領域 |

政府資料開放授權條款：https://data.gov.tw/license
"""


def copy(source: Path, target: Path) -> None:
    if not source.exists():
        sys.exit(f"missing: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, target, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
    else:
        shutil.copy2(source, target)


def add_python(runtime: Path, target: Path) -> str:
    """Copies the runtime without the parts the editor never uses. Returns its version."""
    binary = runtime / "bin/python3"
    if not binary.exists():
        sys.exit(f"--python: no bin/python3 in {runtime}")
    copy(runtime, target)
    for unused in PYTHON_UNUSED:
        path = target / unused
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
    return next((p.name.removeprefix("python") for p in (target / "lib").glob("python3.*")), "3")


def add_fonts(resources: Path) -> None:
    for folder in FONT_FOLDERS:
        for file in sorted((FONTS / folder).iterdir()):
            if file.suffix in FONT_SUFFIXES:
                copy(file, resources / "fonts/Library/Fonts" / file.name)      # the engine scans $HOME/Library/Fonts
            elif file.name in LICENCE_NAMES:
                copy(file, resources / "licenses/fonts" / folder / file.name)


def build(runtime: Path, out: Path) -> Path:
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    app = out / f"{APP_NAME}.app"
    if app.exists():
        shutil.rmtree(app)
    contents = app / "Contents"
    resources = contents / "Resources"
    for part in ("geomaps", "editor", "VERSION"):
        copy(REPO / part, resources / "app" / part)
    python_version = add_python(runtime, resources / "python")
    copy(ENGINE / "rustgis-cli", resources / "engine/rustgis-cli")
    copy(ENGINE / "LICENSE", resources / "licenses/rustgis/LICENSE")
    copy(ENGINE / "THIRD-PARTY-LICENSES.txt", resources / "licenses/rustgis/THIRD-PARTY-LICENSES.txt")
    add_fonts(resources)
    for source, folder in DATA.items():
        copy(WORK / source, resources / "data" / folder / Path(source).name)
    (resources / "licenses/NOTICE.md").write_text(NOTICE.format(version=version, python=python_version), encoding="utf-8")

    launcher = contents / "MacOS/launcher"
    launcher.parent.mkdir(parents=True)
    launcher.write_text(LAUNCHER, encoding="utf-8")
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    with open(contents / "Info.plist", "wb") as f:
        plistlib.dump({"CFBundleName": APP_NAME, "CFBundleDisplayName": APP_NAME, "CFBundleIdentifier": BUNDLE_ID,
                       "CFBundleExecutable": "launcher", "CFBundlePackageType": "APPL", "CFBundleVersion": version,
                       "CFBundleShortVersionString": version, "LSMinimumSystemVersion": MINIMUM_MACOS,
                       "LSArchitecturePriority": ["arm64"], "NSHighResolutionCapable": True,
                       # No Dock icon or menu bar: the program has no window of its own, and one that held the
                       # focus would keep the browser window with the editor behind whatever was in front.
                       "LSUIElement": True}, f)
    return app


def archive(app: Path) -> Path:
    """A zip that keeps permissions and symbolic links, as Finder's Compress does."""
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    target = app.parent / f"geo-teacher-maps-{version}-mac-arm64.zip"
    target.unlink(missing_ok=True)
    subprocess.run(["ditto", "-c", "-k", "--keepParent", str(app), str(target)], check=True)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--python", type=Path, required=True, help="an unpacked relocatable CPython")
    parser.add_argument("--out", type=Path, default=WORKSPACE / "dist")
    parser.add_argument("--no-zip", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    app = build(args.python.resolve(), args.out.resolve())
    sys.stdout.write(f"{app}\n")
    if not args.no_zip:
        sys.stdout.write(f"{archive(app)}\n")


if __name__ == "__main__":
    main()
