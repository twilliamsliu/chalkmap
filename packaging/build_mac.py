#!/usr/bin/env python3
"""Builds the Mac application: one folder a teacher can double-click, with everything inside.

    python3 packaging/build_mac.py --python PATH/TO/python [--out DIST]

`--python` is an unpacked relocatable CPython (python-build-standalone, `install_only_stripped`),
whose `bin/python3` runs wherever the folder is put. The engine, fonts and data come from the
workspace this repo sits in. The program the user opens is the shell in `shell/mac/`, compiled here
with `swiftc` (Apple's Command Line Tools). Nothing is downloaded and nothing built here is run.

The application carries no developer's signature, only the local ("ad hoc") one that seals its
contents. The first time it is opened macOS asks the user to allow it.
"""
from __future__ import annotations

import argparse
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKSPACE = REPO.parent
APP_NAME, BUNDLE_ID = "地理出圖", "tw.geo-teacher-maps.editor"
EXECUTABLE, ICON = "GeoTeacherMaps", "AppIcon"
MINIMUM_MACOS = "13.0"
SWIFT_TARGET = f"arm64-apple-macos{MINIMUM_MACOS}"
LANGUAGE = "zh-Hant"
RECIPE_EXTENSION, RECIPE_TYPE, RECIPE_KIND = "geomap", f"{BUNDLE_ID}.recipe", "地理出圖配方"
SHELL = REPO / "shell/mac"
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
PYTHON_UNUSED = ["include", "share", "bin/idle3*", "bin/pip*", "bin/pydoc3*", "bin/python3*-config",
                 "lib/python3.*/test", "lib/python3.*/idlelib", "lib/python3.*/tkinter", "lib/python3.*/turtledemo",
                 "lib/python3.*/ensurepip", "lib/python3.*/site-packages/pip*", "lib/python3.*/config-3.*-darwin",
                 "lib/python3.*/lib-dynload/_tkinter*", "lib/tcl*", "lib/tk*", "lib/itcl*", "lib/thread*",
                 "lib/libtcl*", "lib/libtk*", "lib/pkgconfig"]
# Programs inside Resources that the shell or the server starts. Each must carry a signature of its own:
# the system kills an unsigned program on Apple silicon, and the application's seal does not sign them.
HELPERS = ["python/bin/python3", "engine/rustgis-cli"]
FONT_SUFFIXES, LICENCE_NAMES = {".otf", ".ttf"}, {"LICENSE", "OFL.txt"}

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
| 2026 年版全臺灣 20 公尺網格數值地形模型 DTM 資料（本程式已將高度取為整數公尺） | 內政部地政司 | 政府資料開放授權條款－第 1 版 |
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
    for pattern in PYTHON_UNUSED:
        for path in sorted(target.glob(pattern)):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
    return next((p.name.removeprefix("python") for p in (target / "lib").glob("python3.*")), "3")


def add_fonts(resources: Path) -> None:
    for folder in FONT_FOLDERS:
        for file in sorted((FONTS / folder).iterdir()):
            if file.suffix in FONT_SUFFIXES:
                copy(file, resources / "fonts/Library/Fonts" / file.name)      # the engine scans $HOME/Library/Fonts
            elif file.name in LICENCE_NAMES:
                copy(file, resources / "licenses/fonts" / folder / file.name)


def info_plist(version: str) -> dict:
    """What the system reads about the application: how to start it, which files are its own, its language."""
    return {
        "CFBundleName": APP_NAME, "CFBundleDisplayName": APP_NAME, "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": EXECUTABLE, "CFBundleIconFile": ICON, "CFBundlePackageType": "APPL",
        "CFBundleVersion": version, "CFBundleShortVersionString": version, "CFBundleInfoDictionaryVersion": "6.0",
        "LSMinimumSystemVersion": MINIMUM_MACOS, "LSArchitecturePriority": ["arm64"],
        "LSApplicationCategoryType": "public.app-category.education",
        "NSPrincipalClass": "NSApplication", "NSHighResolutionCapable": True, "NSSupportsAutomaticGraphicsSwitching": True,
        # The only language there is, so the system's own panels use it whatever the Mac is set to.
        "CFBundleDevelopmentRegion": LANGUAGE, "CFBundleLocalizations": [LANGUAGE],
        # The page comes from this program's own server on 127.0.0.1, over plain HTTP.
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "UTExportedTypeDeclarations": [{
            "UTTypeIdentifier": RECIPE_TYPE, "UTTypeDescription": RECIPE_KIND, "UTTypeConformsTo": ["public.json"],
            "UTTypeTagSpecification": {"public.filename-extension": [RECIPE_EXTENSION]}}],
        "CFBundleDocumentTypes": [{
            "CFBundleTypeName": RECIPE_KIND, "CFBundleTypeRole": "Editor", "LSHandlerRank": "Owner",
            "LSItemContentTypes": [RECIPE_TYPE]}],
    }


def compile_shell(target: Path) -> None:
    """Compiles shell/mac into the program the user opens."""
    sources = sorted(str(file) for file in SHELL.glob("*.swift"))
    if not sources:
        sys.exit(f"missing: {SHELL}/*.swift")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["swiftc", "-swift-version", "5", "-O", "-target", SWIFT_TARGET, *sources, "-o", str(target)], check=True)
    except FileNotFoundError:
        sys.exit("swiftc not found: install Apple's Command Line Tools (xcode-select --install)")
    except subprocess.CalledProcessError as error:
        sys.exit(f"the shell did not compile (swiftc exit {error.returncode})")


def seal(app: Path) -> None:
    """Signs the application ad hoc: no developer identity, but its contents are sealed and consistent.

    Without it the program's own signature (the linker's) does not cover Info.plist and the resources,
    and macOS calls a downloaded copy "damaged" instead of asking the user whether to open it.
    """
    try:
        subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True, capture_output=True)
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        sys.exit(f"could not seal the application: {getattr(error, 'stderr', b'').decode(errors='replace') or error}")


def verify(app: Path) -> None:
    """Stops the build if the seal or a helper program's own signature would not pass on the user's Mac."""
    for target in [app, *(app / "Contents/Resources" / helper for helper in HELPERS)]:
        checked = subprocess.run(["codesign", "--verify", "--strict", str(target)], capture_output=True)
        if checked.returncode != 0:
            sys.exit(f"signature check failed: {target}\n{checked.stderr.decode(errors='replace')}")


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

    compile_shell(contents / "MacOS" / EXECUTABLE)
    copy(REPO / "packaging" / f"{ICON}.icns", resources / f"{ICON}.icns")
    (resources / f"{LANGUAGE}.lproj").mkdir()
    (resources / f"{LANGUAGE}.lproj/InfoPlist.strings").write_text(
        f'CFBundleName = "{APP_NAME}";\nCFBundleDisplayName = "{APP_NAME}";\n', encoding="utf-16")
    (contents / "PkgInfo").write_text("APPL????", encoding="ascii")
    with open(contents / "Info.plist", "wb") as f:
        plistlib.dump(info_plist(version), f)
    seal(app)
    verify(app)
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
