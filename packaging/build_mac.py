#!/usr/bin/env python3
"""Builds the Mac application: one folder a user can double-click, with everything inside.

    python3 packaging/build_mac.py --python PATH/TO/python [--out DIST]

`--python` is an unpacked relocatable CPython (python-build-standalone, `install_only_stripped`),
whose `bin/python3` runs wherever the folder is put. The engine, fonts and data come from the
workspace this repo sits in. The program the user opens is the shell in `shell/mac/`, compiled here
with `swiftc` (Apple's Command Line Tools). Nothing is downloaded and nothing built here is run; the
templates' small pictures are drawn by this checkout's own code with the workspace's engine.

The application carries no developer's signature, only the local ("ad hoc") one that seals its
contents. The first time it is opened macOS asks the user to allow it.

The engine and the Python runtime are programs from elsewhere that go out inside the application: each is
checked against `packaging/pins.json` (the release it came from and its SHA-256) before it is put in, and the
build stops if one differs. Upgrading either means recording the new release's checksums there first.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from geomaps import packs, prepare                 # noqa: E402  what the added data sets' files and prepared layers are called
from geomaps.catalog import OVERLAYS                 # noqa: E402  the overlay files the application carries
from geomaps.paths import CHANNELS_AT, FAULTS_AT, TRIBUTARIES_AT       # noqa: E402
WORKSPACE = REPO.parent
# The application is Chalkmap.app, as the project is named; what the Finder, the Dock and the menus show is its
# Traditional Chinese name, from its only localisation (LSHasLocalizedDisplayName, zh-Hant.lproj/InfoPlist.strings).
# The identifier is under the author's own GitHub address (twilliamsliu.github.io), a name that is theirs to use.
BUNDLE_NAME, DISPLAY_NAME, BUNDLE_ID = "Chalkmap", "地理出圖", "io.github.twilliamsliu.chalkmap"
PRODUCT_NAME = f"{BUNDLE_NAME} {DISPLAY_NAME}"
EXECUTABLE, ICON = "Chalkmap", "AppIcon"
ARCHIVE_NAME = "chalkmap-{version}-mac-arm64.zip"
MINIMUM_MACOS = "13.0"
SWIFT_TARGET = f"arm64-apple-macos{MINIMUM_MACOS}"
LANGUAGE = "zh-Hant"
OLD_RECIPE_EXTENSION = "geomap"        # recipe files saved until 0.18.0: still the application's to open
RECIPE_EXTENSION, RECIPE_TYPE, RECIPE_KIND = "chalkmap", f"{BUNDLE_ID}.recipe", "地理出圖地圖檔"
DATA_KIND = "圖資（加裝用）"
SHELL = REPO / "shell/mac"
# What the programs from elsewhere must be: their releases and checksums (see check_engine, check_python).
PINS_FILE = REPO / "packaging/pins.json"
PINS = json.loads(PINS_FILE.read_text(encoding="utf-8"))
ENGINE = WORKSPACE / "tools" / PINS["engine"]["folder"]
ENGINE_TARBALL = WORKSPACE / "tools/dist" / PINS["engine"]["tarball"]["file"]
# Left out of the checksums of the runtime, as copy() leaves them out of the application.
UNHASHED = ("__pycache__", ".DS_Store")
FONTS = WORKSPACE / "fonts/src"
FONT_FOLDERS = ["noto-sans-tc", "noto-serif-tc", "lxgw-wenkai-tc", "jf-openhuninn", "iansui"]
WORK = WORKSPACE / "data/work"
# Run as the installed program, with no data sets added: draws the small picture of every template that
# needs none but the rivers it carries, which also prepares the layers it needs. A template that draws the
# elevation model gets no picture: that is the user's own download, and nothing made from it is shipped.
DRAW_TEMPLATES = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from geomaps import catalog, templates
cat = catalog.load()
world = catalog.load_world().codes if catalog.WORLD_FILE.exists() else []
for template in templates.offered(cat, world):
    try:
        templates.thumbnail(template["id"], cat, world, Path(sys.argv[2]), sys.argv[3])
    except templates.NeedsPacks:
        pass
"""
# Not names_ (they depend on the view), nor anything of the elevation model. The rivers are cut for their templates.
PREPARED_KINDS = ("area_", "towns_", "overlay_", "climate_", "world_", "graticule_", *(f"{kind}_" for part in (CHANNELS_AT[0], TRIBUTARIES_AT[0])
                                                     for kind in prepare.KINDS_OF_PART[part]))
# Overlays the application does not carry. The active faults are withheld in this version (geomaps/packs.py):
# their file is not licensed to be passed on (DATA-SOURCES.md).
NOT_CARRIED = (FAULTS_AT[1],)
# How long a step of the build may take before it is taken for stuck: drawing every template, and each tool run.
DRAW_SECONDS, TOOL_SECONDS = 1800, 600
# Source under data/work, and where it goes under Resources/data. Matches geomaps.paths. The elevation model
# is not here: a user downloads it and adds it (geomaps/packs.py).
DATA = {"territory/county_regions.geojson": "territory", "territory/town_regions.geojson": "territory",
        "territory/factories.json": "territory",
        "world/countries.geojson": "world", "climate/climate_normals.json": "climate",
        "stations/station_normals.json": "stations",
        **{f"overlays/{name}": "overlays" for name in dict.fromkeys(overlay.file for overlay in OVERLAYS) if name not in NOT_CARRIED}}
# The agency's own downloads of the rivers, put in as a user would add them (geomaps/packs.py), into the
# application's carried folder (Resources/data/packs, as geomaps.paths has it). Each must be a known edition.
CARRIED_SOURCES = [WORKSPACE / "data/raw/rivers/riverpoly.zip", WORKSPACE / "data/raw/rivers/rivertrib.zip"]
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
COPYRIGHT = f"{PRODUCT_NAME} Copyright © 2026 Williams Liu (twilliamsliu)。以 Apache License 2.0 釋出。"
# The libraries compiled into the macOS runtime (their licences: packaging/licenses/python).
PYTHON_LIBRARIES = "bzip2、Expat、libedit、libffi、liblzma（XZ Utils）、libuuid、mpdecimal、ncurses、OpenSSL 3、SQLite、zlib、Zstandard"
OWN_NOTICES = ["LICENSE", "DATA-SOURCES.md"]  # this project's own licence and its list of data sources

NOTICE = """# Chalkmap 地理出圖 {version}

Chalkmap 地理出圖 Copyright 2026 Williams Liu (twilliamsliu)，以 Apache License 2.0 釋出，全文在本資料夾的 `LICENSE`。
這個應用程式另外包含下列元件與圖資，各有自己的授權；授權全文都在本資料夾裡。
每份圖資的資料集編號、取得來源、檢查碼與加工方式列在 `DATA-SOURCES.md`。

## 程式

- RustGIS 命令列工具 0.6.0（出圖引擎，未修改）：Apache-2.0，https://github.com/opengeos/RustGIS ，授權全文在 `rustgis/`。
- CPython {python}（執行環境，未修改）：PSF-2.0，https://github.com/astral-sh/python-build-standalone ，授權全文在 `python/LICENSE.cpython.txt`；CPython 本身內含的其他軟體（例如 Mersenne Twister、SipHash）的授權在 `python/LICENSE.cpython-incorporated.txt`。
- CPython 執行環境內含的函式庫 {libraries}：各自的授權，全文在 `python/`。
- 色票 ColorBrewer 2.0，Copyright (c) 2002 Cynthia Brewer, Mark Harrower, and The Pennsylvania State University：Apache-2.0，https://colorbrewer2.org 。
- 色票 viridis：CC0，https://github.com/BIDS/colormap 。

## 字型

五套字型都依 SIL Open Font License 1.1 授權，檔案未經修改，各自的授權全文在 `fonts/`。這份授權允許免費使用、商業使用與再散布；
不能單獨販售字型本身。用這些字型做出來的地圖（圖片與 PDF）不受字型授權限制。

- Noto Sans TC 2.004（Regular、Bold）：© 2014-2021 Adobe (http://www.adobe.com/)。https://github.com/notofonts/noto-cjk 。Noto 是 Google Inc. 的商標。
- Noto Serif TC 2.003（Regular、Bold）：© 2017-2024 Adobe (http://www.adobe.com/)。https://github.com/notofonts/noto-cjk 。
- 霞鶩文楷 TC（LXGW WenKai TC）1.530：Copyright 2022-2026 The LXGW WenKai Project Authors，衍生自 Klee One（Copyright 2020 The Klee Project Authors）。
  https://github.com/lxgw/LxgwWenkaiTC 。Klee 是 Fontworks 的商標。
- jf open 粉圓 2.1：Copyright (c) 2010 MOTOYA CO.,LTD.；Copyright (c) 2011-2016 The Varela Round Project Authors；
  Copyright (c) 2020-2024 justfont Co., LTD.。https://github.com/justfont/open-huninn-font 。
  漢字部分衍生自以 Apache License 2.0 釋出的 Kosugi Maru（說明在 `fonts/jf-openhuninn/`，Apache License 2.0 全文在本資料夾的 `LICENSE`）。保留字型名稱：'open huninn'、'huninn'、'Varela'、'Varela Round'，修改過的字型不得使用這些名稱。
- 芫荽（Iansui）1.012：Copyright 2025 The Iansui Project Authors，衍生自 Klee One（Copyright 2020 The Klee Project Authors）。
  https://github.com/ButTaiwan/iansui 。Klee 是 Fontworks 的商標。

## 圖資

### 依「政府資料開放授權條款－第 1 版」提供的資料

顯名聲明（提供機關 [年份] [資料名稱與版本]）：

- 內政部國土測繪中心 [2025] [直轄市、縣市界線(TWD97經緯度)，1140318 版]
- 內政部國土測繪中心 [2025] [鄉鎮市區界線(TWD97經緯度)，1140318 版]（點數經簡化）
- 國家發展委員會 [2024] [1-1 土地面積、戶數、人口數、人口密度、年齡結構及扶養比例，2024 年底資料]（原始統計：內政部）
- 內政部戶政司 [2024] [村里戶數、單一年齡人口（新增區域代碼），113 年 12 月]（加總成鄉鎮市區，算出老化指數與扶養比）
- 內政部戶政司 [2024] [各鄉鎮市區人口密度，113 年]
- 內政部國土測繪中心 [2026] [國道及省道(含快速公路以上等級)道路中線，1151110 版]（只取國道主線、快速公路與省道，點數經簡化）
- 內政部國土測繪中心 [2026] [臺灣鐵路，1150409 版；臺鐵車站，1151110 版]
- 內政部國土測繪中心 [2024] [高速鐵路，1130417 版]；[2021] [高鐵車站，1101208 版]
- 內政部國土測繪中心 [2026] [捷運、捷運車站，1151110 版；輕軌捷運，1150409 版；輕軌捷運車站]
- 內政部國家公園署 [2026] [國家公園地理資訊圖層彙整（各園區最新計畫圖，合併成園區外框）；國家重要濕地（重要濕地範圍圖），1150109 版]
- 農業部林業及自然保育署 [2026] [自然保留區，1152 版；自然保護區，1151 版；野生動物保護區，1141 版；野生動物重要棲息環境，1151 版]
- 農業部農村發展及水土保持署 [2026] [115年度1753條土石流潛勢溪流圖及影響範圍圖、115年度94處大規模崩塌潛勢區]
- 經濟部產業發展署 [2026] [登記工廠名錄，115 年 10 月]（只帶各縣市、鄉鎮市區、各產業的工廠家數；名錄本身與其中的負責人姓名不隨程式散布）
- 交通部中央氣象署 [2026] [地震目錄（E-A0073-002），1990–2025 年]（只取規模 5 以上）
- 交通部中央氣象署 [2026] [月平均-地面測站資料（C-B0027-001）；氣象測站基本資料（C-B0074-001），2026 年 11 月下載]（有人氣象站 1991–2020 年月平均）
- 國家科學及技術委員會 [2026] [網格化觀測溫度月資料、網格化觀測雨量月資料]（由國家災害防救科技中心開放資料服務下載；算成 1991–2020 年平均）
- 外交部 [2026] [外交部全球資訊網地區與國家中英文名稱對照表，2026 年 11 月下載]
- 經濟部水利署 [2020] [河川河道，檔案日期 2020 年 10 月]（資料集 {numbers[river-channels]}，見下方「河川圖資的授權」）
- 經濟部水利署 [2020] [河川支流，檔案日期 2020 年 10 月]（資料集 {numbers[river-tributaries]}，見下方「河川圖資的授權」）

此開放資料依政府資料開放授權條款 (Open Government Data License) 進行公眾釋出，使用者於遵守本條款各項規定之前提下，得利用之。

政府資料開放授權條款：https://data.gov.tw/license

本程式畫出的每一張地圖，下方都印有所用圖資的提供機關與版本，以及「依政府資料開放授權條款第 1 版利用」的字樣。
這一行不能關掉：條款要求由開放資料做成的衍生物也要標示來源。把地圖再放進講義、簡報或網頁時，請保留這一行。

### 使用者自己加裝的資料（不隨程式散布）

地形（數值地形模型）的圖資**不包含在這個應用程式裡**。使用者自行向機關取得後，在「圖資管理」加裝；
本程式只在使用者的電腦上讀取、檢查與轉換，不會散布這些資料，也不會連上網路下載。

- 內政部地政司 [2026] [2026年版全臺灣20公尺網格數值地形模型DTM資料]（資料集 {numbers[elevation]}）

活動斷層（經濟部地質調查及礦業管理中心）這個版本不提供：機關的斷層線資料沒有提供下載，授權也沒有明確涵蓋再散布。

上面是本程式認得的版本。加裝其他版本時，地圖下方的資料來源會印出實際加裝的版本。

### 各份資料的年份是什麼意思

- 縣市界線「2025 年 3 月版」：機關公布的版次（1140318）。
- 人口「2024 年底」：統計數字所指的時間點。
- 數值地形模型「2026 年版」：機關公布的版次。各圖幅實際測製的年度不一，機關沒有逐幅標示，所以高程不代表 2026 年當時的地形。
- 河川「檔案日期 2020 年 10 月」：機關沒有標示版次，也沒有標示資料的調查或統計年度；這是機關所提供檔案上的日期，不是河道現況的年份。
- 國名「2026 年 11 月下載」：對照表每日更新，這是取得的時間。

### 數值地形模型是 DTM

這份資料是不含建築物與植被的地表高程（數值地形模型，DTM／DEM）。資料集頁面的下載連結曾標成「DSM」（數值地表模型，含建物與植被），
與同一頁的標題、說明、關鍵字和檔案索引（「數值高程模型資料」）不一致。本程式實際讀取高程值確認過：臺北 101（樓高 508 公尺）周圍 300 公尺內的高程是 5 到 11 公尺，
高雄 85 大樓（樓高 348 公尺）周圍是 0 到 4 公尺，都是地面的高度，沒有建築物的高度。

### 河川圖資的授權

兩份河川資料集在政府資料開放平臺上標示為「政府資料開放授權條款－第 1 版」，但資料集說明另外寫著
「用以提供各政府機關及受政府機關委託計畫之民間機構、團體或學術單位使用」，兩者不一致。
作者於 2026 年 11 月 16 日去函經濟部水利署詢問，水利署於 2026 年 11 月 27 日回覆（案件編號 11511017）：
這兩項圖資都依「政府資料開放授權條款－第 1 版」開放，使用者可依該條款使用，不限目的、時間及地域；
資料集說明的不一致之處，水利署將調整。本程式因此附上這兩份河川資料。

### 其他

- 世界各國國界：Natural Earth 1:50m Admin 0 – Countries，5.1.2 版，公有領域（https://www.naturalearthdata.com）。

### 本程式做過的加工

- 縣市界線：依地區（臺灣本島、澎湖、金門、馬祖等）拆開，並加上人口數與人口密度欄位。
- 數值地形模型（使用者加裝時，在使用者的電腦上）：高度四捨五入為整數公尺，格網與範圍不變。
- 河川河道、河川支流：檔案原樣附上，未修改；出圖時才裁切，並把同名的河道合併。
- 世界各國：加上中文國名與所屬洲別。國名依外交部對照表，表中沒有的沿用 Natural Earth 的中文名。
  下列六個是本程式自行設定的課堂慣用稱呼，不是外交部對照表或 Natural Earth 的用語：臺灣（TWN）、中國（CHN）、南韓（KOR）、北韓（PRK）、美國（USA）、英國（GBR）。
  錫亞琴冰川（KAS，爭議地區）不標名稱。國界依 Natural Earth 的畫法，它以各地實際管轄的現況為準。
- 為了加快第一次出圖，應用程式裡附有幾個範本預先算好的行政區圖層、河川圖層與範本縮圖，都是由上列隨程式附上的圖資依上述方式做出來的衍生物。
  需要地形的範本，縮圖是在使用者加裝後才在使用者的電腦上畫出來的。

## 聲明

- 上列機關與來源並未認可、推薦或背書本程式，也不對本程式或其產出的地圖負責。
- 圖資經過上述加工，內容若與原始資料不同，以各機關公布的原始資料為準。
- 本程式產出的地圖僅供參考，不能當作行政界線、地籍、河川區域或其他法定範圍的依據。中央管河川的範圍以經濟部公告為準。
- 本程式依 Apache License 2.0 以「現狀」提供，不附任何明示或默示的擔保。
"""


def copy(source: Path, target: Path) -> None:
    if not source.exists():
        sys.exit(f"missing: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, target, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
    else:
        shutil.copy2(source, target)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_digest(root: Path) -> tuple:
    """(SHA-256, number of entries) of a folder: every file's path and checksum, every symbolic link's path and
    target, in order of path. What copy() leaves out (UNHASHED, *.pyc) is left out here too."""
    lines = []
    for path in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
        name = path.relative_to(root).as_posix()
        if any(part in UNHASHED for part in path.relative_to(root).parts) or path.suffix == ".pyc":
            continue
        if path.is_symlink():
            lines.append(f"L {name} {os.readlink(path)}")
        elif path.is_file():
            lines.append(f"F {name} {sha256_of(path)}")
    return hashlib.sha256("\n".join(lines).encode()).hexdigest(), len(lines)


def mismatch(what: str, path: Path, wanted: str, found: str) -> None:
    sys.exit(f"{what} is not the pinned one: {path}\n  pinned   {wanted}\n  found    {found}\n"
             f"Put the release named in {PINS_FILE.name} in its place, or, upgrading on purpose, record the new one there.")


def check_engine(pins: dict = PINS["engine"], folder: Path = ENGINE, tarball: Path = ENGINE_TARBALL) -> None:
    """Stops the build unless the engine is the release pinned: its program, and the release's archive if it is
    kept (tools/dist), whose copy of the program must be the same."""
    binary = folder / pins["binary"]["path"]
    if not binary.is_file():
        sys.exit(f"missing: {binary}")
    found = sha256_of(binary)
    if found != pins["binary"]["sha256"]:
        mismatch("the engine", binary, pins["binary"]["sha256"], found)
    if not tarball.exists():
        sys.stdout.write(f"note: {tarball} is not here; the engine was checked by its own checksum only\n")
        return
    found = sha256_of(tarball)
    if found != pins["tarball"]["sha256"]:
        mismatch("the engine's release archive", tarball, pins["tarball"]["sha256"], found)
    member = f"{pins['folder']}/{pins['binary']['path']}"
    with tarfile.open(tarball) as archive:
        source = archive.extractfile(member)
        if source is None:
            sys.exit(f"{tarball} has no {member}")
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != pins["binary"]["sha256"]:
        mismatch(f"the engine in {tarball.name}", binary, pins["binary"]["sha256"], digest.hexdigest())


def check_python(runtime: Path, pins: dict = PINS["python"]) -> None:
    """Stops the build unless the runtime given is the release pinned: its interpreter and its library."""
    for key in ("binary", "library"):
        file = runtime / pins[key]["path"]
        if not file.is_file():
            sys.exit(f"--python: no {pins[key]['path']} in {runtime} (the pinned runtime is CPython {pins['version']})")
        found = sha256_of(file)
        if found != pins[key]["sha256"]:
            mismatch("the Python runtime", file, pins[key]["sha256"], found)


def check_bundled_python(target: Path, pins: dict = PINS["python"]) -> None:
    """Stops the build unless the runtime as put in the application (with PYTHON_UNUSED taken out) is, file for
    file, the one pinned: a changed module of the standard library is caught as well as a changed interpreter."""
    found, count = tree_digest(target)
    wanted = pins["bundled_tree"]
    if (found, count) != (wanted["sha256"], wanted["entries"]):
        mismatch("the Python runtime's files", target, f"{wanted['sha256']} ({wanted['entries']} entries)", f"{found} ({count} entries)")


def add_python(runtime: Path, target: Path) -> str:
    """Copies the runtime without the parts the editor never uses. Returns its version."""
    binary = runtime / "bin/python3"
    if not binary.exists():
        sys.exit(f"--python: no bin/python3 in {runtime}")
    check_python(runtime)
    copy(runtime, target)
    for pattern in PYTHON_UNUSED:
        for path in sorted(target.glob(pattern)):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
    check_bundled_python(target)
    return next((p.name.removeprefix("python") for p in (target / "lib").glob("python3.*")), "3")


def add_fonts(resources: Path) -> None:
    for folder in FONT_FOLDERS:
        for file in sorted((FONTS / folder).iterdir()):
            if file.suffix in FONT_SUFFIXES:
                copy(file, resources / "fonts/Library/Fonts" / file.name)      # the engine scans $HOME/Library/Fonts
            elif file.name in LICENCE_NAMES:
                copy(file, resources / "licenses/fonts" / folder / file.name)
        notes = REPO / "packaging/licenses/fonts" / folder
        for file in sorted(notes.iterdir()) if notes.is_dir() else []:
            copy(file, resources / "licenses/fonts" / folder / file.name)     # what the program says of the font's own licence


def add_carried(resources: Path) -> None:
    """Puts the rivers in, from the agency's own zips, as the program adds data: checked, with their manifests.
    Stops the build unless both parts go in as editions the program knows."""
    carried = resources / "data/packs"
    outcome = packs.add(CARRIED_SOURCES, carried, lambda what: None, "build")
    added = {entry["part"]: entry["verified"] for entry in outcome.added}
    wanted = {part for pack in packs.CARRIED_PACKS for part in packs.PACKS[pack].parts}
    if outcome.problems or outcome.unverified or set(added) != wanted or not all(added.values()):
        sys.exit(f"the rivers did not go in as known editions: {outcome.as_json()}")
    (carried / packs.LOCK).unlink(missing_ok=True)       # nothing is added inside the application: no lock to keep
    # Adding keeps a user's own folders to the user; the application's are read by every account on the Mac.
    for path in [carried, *carried.rglob("*")]:
        path.chmod(0o755 if path.is_dir() else 0o644)


def add_drawn(resources: Path, version: str) -> None:
    """Draws each template once with the bundle's own data, and keeps what that leaves behind.

    The small pictures go to data/thumbnails, so the first screen of a new installation shows them at once.
    The layers cut for the templates go to data/prepared, so a template opens at once the first time too.
    Templates that draw the elevation model are passed over (see DRAW_TEMPLATES). Both are named as the
    installed program will name them (geomaps.templates, geomaps.prepare): it runs here as if installed.
    """
    with tempfile.TemporaryDirectory(prefix="chalkmap-build-") as cache:
        # A packs folder of its own, empty: the builder's own added data must not end up in the application.
        # The rivers are read from the application's carried folder, put in before (add_carried).
        subprocess.run([sys.executable, "-c", DRAW_TEMPLATES, str(REPO), str(resources / "data/thumbnails"), version], check=True, timeout=DRAW_SECONDS,
                       env={**os.environ, "CHALKMAP_RESOURCES": str(resources), "CHALKMAP_CACHE": cache,
                            "CHALKMAP_PACKS": str(Path(cache) / "no-packs")})
        for file in sorted(Path(cache).glob("*.geojson")):
            if file.name.startswith(PREPARED_KINDS):
                copy(file, resources / "data/prepared" / file.name)


# Names of files made from the data sets a user adds (the elevation model), which must never be in the
# application. Taken from geomaps.packs (the files) and geomaps.prepare (the layers cut from them), which say what they are.
ADDED_PARTS = [part for part in packs.PARTS.values() if packs.PACK_OF_PART[part.id] not in packs.CARRIED_PACKS]
ADDED_DATA_NAMES = tuple(sorted({Path(name).stem for part in ADDED_PARTS for name in part.files}
                                | {f"{kind}_" for part in ADDED_PARTS for kind in prepare.KINDS_OF_PART[part.id]}))


def notice(version: str, python_version: str, libraries: str = PYTHON_LIBRARIES) -> str:
    """NOTICE.md for this build; the data sets' numbers are geomaps.packs's. `libraries`: those in the runtime carried."""
    return NOTICE.format(version=version, python=python_version, libraries=libraries,
                         numbers={p.id: p.number for p in packs.PARTS.values()})


def shipped_added_data(resources: Path) -> list:
    """Files under the application's data made from the data sets a user adds: there must be none."""
    return sorted(str(f.relative_to(resources)) for f in (resources / "data").rglob("*") if f.name.startswith(ADDED_DATA_NAMES))


def not_carried(resources: Path) -> list:
    """Files under the application's data that it must not carry (NOT_CARRIED): there must be none."""
    return sorted(str(f.relative_to(resources)) for f in (resources / "data").rglob("*") if f.name in NOT_CARRIED)


def info_plist(version: str) -> dict:
    """What the system reads about the application: how to start it, which files are its own, its language."""
    return {
        # The names the system shows come from zh-Hant.lproj (build): these are the ones it falls back on,
        # and the Finder shows the localised one only while the folder is named as these say (Chalkmap.app).
        "CFBundleName": BUNDLE_NAME, "CFBundleDisplayName": BUNDLE_NAME, "LSHasLocalizedDisplayName": True,
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": EXECUTABLE, "CFBundleIconFile": ICON, "CFBundlePackageType": "APPL",
        "CFBundleVersion": version, "CFBundleShortVersionString": version, "CFBundleInfoDictionaryVersion": "6.0",
        "LSMinimumSystemVersion": MINIMUM_MACOS, "LSArchitecturePriority": ["arm64"],
        "LSApplicationCategoryType": "public.app-category.education",
        "NSHumanReadableCopyright": COPYRIGHT,
        "NSPrincipalClass": "NSApplication", "NSHighResolutionCapable": True, "NSSupportsAutomaticGraphicsSwitching": True,
        # The only language there is, so the system's own panels use it whatever the Mac is set to.
        "CFBundleDevelopmentRegion": LANGUAGE, "CFBundleLocalizations": [LANGUAGE],
        # The page comes from this program's own server on 127.0.0.1, over plain HTTP.
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "UTExportedTypeDeclarations": [{
            "UTTypeIdentifier": RECIPE_TYPE, "UTTypeDescription": RECIPE_KIND, "UTTypeConformsTo": ["public.json"],
            "UTTypeTagSpecification": {"public.filename-extension": [RECIPE_EXTENSION, OLD_RECIPE_EXTENSION]}}],
        "CFBundleDocumentTypes": [{
            "CFBundleTypeName": RECIPE_KIND, "CFBundleTypeRole": "Editor", "LSHandlerRank": "Owner",
            "LSItemContentTypes": [RECIPE_TYPE]}, {
            # The agencies' downloads, to add as data (geomaps/packs.py): taken when dropped on the icon,
            # never offered to open such files by default ("None").
            "CFBundleTypeName": DATA_KIND, "CFBundleTypeRole": "Viewer", "LSHandlerRank": "None",
            "LSItemContentTypes": ["public.zip-archive", "public.tiff", "public.folder"]}],
    }


def compile_shell(target: Path) -> None:
    """Compiles shell/mac into the program the user opens."""
    sources = sorted(str(file) for file in SHELL.glob("*.swift"))
    if not sources:
        sys.exit(f"missing: {SHELL}/*.swift")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["swiftc", "-swift-version", "5", "-O", "-target", SWIFT_TARGET, *sources, "-o", str(target)], check=True, timeout=TOOL_SECONDS)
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
        subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True, capture_output=True, timeout=TOOL_SECONDS)
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        sys.exit(f"could not seal the application: {getattr(error, 'stderr', b'').decode(errors='replace') or error}")


def verify(app: Path) -> None:
    """Stops the build if the seal or a helper program's own signature would not pass on the user's Mac."""
    for target in [app, *(app / "Contents/Resources" / helper for helper in HELPERS)]:
        checked = subprocess.run(["codesign", "--verify", "--strict", str(target)], capture_output=True, timeout=TOOL_SECONDS)
        if checked.returncode != 0:
            sys.exit(f"signature check failed: {target}\n{checked.stderr.decode(errors='replace')}")


def build(runtime: Path, out: Path) -> Path:
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    check_engine()                       # before anything is built: a wrong engine stops the build at once
    app = out / f"{BUNDLE_NAME}.app"
    if app.exists():
        shutil.rmtree(app)
    contents = app / "Contents"
    resources = contents / "Resources"
    for part in ("geomaps", "editor", "VERSION"):
        copy(REPO / part, resources / "app" / part)
    python_version = add_python(runtime, resources / "python")
    copy(ENGINE / "rustgis-cli", resources / "engine/rustgis-cli")
    if sha256_of(resources / "engine/rustgis-cli") != PINS["engine"]["binary"]["sha256"]:      # changed since it was checked
        mismatch("the engine", resources / "engine/rustgis-cli", PINS["engine"]["binary"]["sha256"], sha256_of(resources / "engine/rustgis-cli"))
    copy(ENGINE / "LICENSE", resources / "licenses/rustgis/LICENSE")
    copy(ENGINE / "THIRD-PARTY-LICENSES.txt", resources / "licenses/rustgis/THIRD-PARTY-LICENSES.txt")
    copy(REPO / "packaging/licenses/python", resources / "licenses/python")      # libraries compiled into the runtime
    copy(resources / f"python/lib/python{python_version}/LICENSE.txt", resources / "licenses/python/LICENSE.cpython.txt")
    for name in OWN_NOTICES:
        copy(REPO / name, resources / "licenses" / name)
    add_fonts(resources)
    for source, folder in DATA.items():
        copy(WORK / source, resources / "data" / folder / Path(source).name)
    add_carried(resources)
    add_drawn(resources, version)
    if shipped_added_data(resources):
        sys.exit(f"the application would carry data the user adds: {shipped_added_data(resources)}")
    if not_carried(resources):
        sys.exit(f"the application would carry data it must not: {not_carried(resources)}")
    (resources / "licenses/NOTICE.md").write_text(notice(version, python_version), encoding="utf-8")

    compile_shell(contents / "MacOS" / EXECUTABLE)
    copy(REPO / "packaging" / f"{ICON}.icns", resources / f"{ICON}.icns")
    (resources / f"{LANGUAGE}.lproj").mkdir()
    (resources / f"{LANGUAGE}.lproj/InfoPlist.strings").write_text(
        f'CFBundleName = "{DISPLAY_NAME}";\nCFBundleDisplayName = "{DISPLAY_NAME}";\n', encoding="utf-16")
    (contents / "PkgInfo").write_text("APPL????", encoding="ascii")
    with open(contents / "Info.plist", "wb") as f:
        plistlib.dump(info_plist(version), f)
    seal(app)
    verify(app)
    return app


def archive(app: Path) -> Path:
    """A zip that keeps permissions and symbolic links, as Finder's Compress does."""
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    target = app.parent / ARCHIVE_NAME.format(version=version)
    target.unlink(missing_ok=True)
    subprocess.run(["ditto", "-c", "-k", "--keepParent", str(app), str(target)], check=True, timeout=TOOL_SECONDS)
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
