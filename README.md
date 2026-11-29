# Chalkmap 地理出圖

**English** · [繁體中文](README.zh-TW.md)

Chalkmap (地理出圖) is an offline map maker for geography teachers in Taiwan. Pick a ready-made map or
start from a blank one, choose the area, the figures and the layers, add titles and notes in
Traditional Chinese, and print or export a clean sheet for a handout, a test or a slide. Everything
runs on the teacher's own Mac, from open government data that comes with the program, and every map
prints its sources. It is free and open source.

> **Screenshot:** to be added before the first public release.

## Features

- **Templates to start from**: population density, blank outline maps for quizzes (填充圖), contours,
  rivers, transport, national parks and protected areas, annual rainfall, station climographs,
  factories, and the world's countries; or set a map up from scratch.
- **Counties or the 368 townships**, coloured by the figures that come with the program (population
  density, aging index, dependency ratio, factory counts by industry) or by your own, from a CSV file
  or cells pasted from a spreadsheet. Manual, natural-break, quantile or equal-interval classes.
- **Layers**: roads, railways, high-speed rail and metro with stations; national parks, protected areas
  and wetlands; debris-flow and landslide zones; earthquake epicentres; rivers; climate maps; and, once
  you add their data, contours, shaded relief and active faults.
- **World maps** with several projections, Traditional Chinese country names, and countries coloured by
  group by hand or from presets (ASEAN, the EU); counties can be grouped the same way (Taiwan's five regions).
- **Your own files**: KML/KMZ (for example from Google My Maps), GeoJSON, GPX, zipped shapefiles, or a
  CSV with coordinates (TWD97 too). They are kept inside your map file.
- **Notes on the map**: text, arrows, lines, boxes and circles, including a circle of a given radius in
  kilometres on the ground.
- **A print layout**: A4, A5, B5 or a 16:9 slide, portrait or landscape; legend, north arrow, scale bar and a locator
  map; a black-and-white mode for photocopies; a colour-blind check for each palette.
- **Export and print**: PNG (300 dpi for print), PDF, print, or copy the picture straight into a slide.
- **Focus mode for the classroom**: a pointer ring and the county under it lit up, measuring distance
  and area, and a guided tour of a lesson's views (專注模式導覽) you step through with PageDown and PageUp, as a
  presenter's remote sends.
- The interface and the maps are in Traditional Chinese; maps are saved as `.chalkmap` files.

## Install (teachers)

You need a Mac with Apple silicon (M1 or later) and macOS 13 (Ventura) or later. Intel Macs are not
supported yet.

1. Download `chalkmap-<version>-mac-arm64.zip` from the [Releases](../../releases) page.
2. **Check the download** (recommended). The release notes give the zip's SHA-256. In Terminal:

   ```sh
   shasum -a 256 ~/Downloads/chalkmap-0.18.0-mac-arm64.zip
   ```

   The long string it prints must match the release notes exactly. If it does not, do not open the
   file; download it again.
3. Double-click the zip, and drag **Chalkmap.app** into **Applications**. Do not run it from Downloads.
4. **Open it the first time.** The app is signed ad hoc but not notarized by Apple (that needs a paid
   Apple developer account), so macOS blocks the first launch. This is expected:
   - **macOS 13 and 14**: Control-click (or right-click) Chalkmap in Applications, choose **打開 (Open)**,
     then **打開** again in the dialog.
   - **macOS 15 and later**: double-click it and close the warning (**完成 / Done**). Open **System
     Settings → Privacy & Security**, scroll to **Security**, click **仍要打開 (Open Anyway)** next to
     the message about Chalkmap, confirm, and enter your password if asked.

   After that it opens with a double-click like any other app.

The step-by-step guide in Traditional Chinese, with updating and removing the app, is
[packaging/安裝說明-Mac.md](packaging/安裝說明-Mac.md).

## Add data packs

Two data sets are not bundled, and the program never downloads anything. If you want them, get them
from the agency once and add them in the program (**圖資管理**, the data manager on the left of the
template wall, or **檔案 → 加裝圖資⋯**). Drag the downloaded file into the window; a zip does not need
to be unpacked. The program checks and converts it on your Mac and keeps it in
`~/Library/Application Support/Chalkmap/packs`, where updates leave it alone.

| For | Agency | What to look for |
|---|---|---|
| Contours and shaded relief | 內政部地政司 (Department of Land Administration, Ministry of the Interior) | 全臺灣20公尺網格數值地形模型DTM資料, data set **178729** on data.gov.tw: the whole-island file (不分幅), a zip of about 250 MB |
| Active faults | 經濟部地質調查及礦業管理中心 (Geological Survey and Mining Management Agency) | the active fault layer file `fault_4326_v2.json` (2021 edition) of the agency's 「臺灣活動斷層 GIS 查詢系統」. It is not on data.gov.tw |

Search for the data set's number or name yourself; this project does not link to downloads. The
faults are not bundled because no licence clearly covers passing the line file on; the feature is in the program, and the data is yours to add. An edition the program
does not know is accepted after a warning if it passes the checks, and the map's source line then
names the edition you added.

## What it does and does not do

- **It runs entirely on your Mac.** The window talks to a small local server that listens on
  127.0.0.1 only and accepts only requests carrying a token made fresh at each launch, so other
  computers, other programs and web pages cannot use it.
- **No telemetry, no account, nothing uploaded.** Your maps, your figures and your files stay where you
  save them.
- **No network access.** The only time anything goes online is when you click an external link, which
  opens in your own browser.
- It writes only to the places you save to and to `~/Library/Application Support/Chalkmap`
  (your agreement to the terms, the cache, the data you added, and a log, `editor.log`, that never
  leaves your Mac).
- Its maps are for teaching. They are not a legal record of boundaries, land or river areas.

## Build from source

What it takes, on a Mac with Apple silicon:

- **Python 3.9 or later.** The program uses the standard library only; there is nothing to install
  with pip.
- **The engine**, [RustGIS](https://github.com/opengeos/RustGIS) `rustgis-cli` **0.6.0**, unmodified.
  Its version and SHA-256 are pinned in [`packaging/pins.json`](packaging/pins.json).
- **For the Mac app**: the Swift compiler from Apple's Command Line Tools, and a relocatable CPython
  from [python-build-standalone](https://github.com/astral-sh/python-build-standalone), also pinned in
  `packaging/pins.json`.
- **The fonts** (Noto Sans TC, Noto Serif TC, LXGW WenKai TC, jf open 粉圓, Iansui), from their own
  releases.
- **The data.** The repository holds no map data. The files the program reads are made by the scripts
  in `prep/` from the agencies' own downloads listed in [DATA-SOURCES.md](DATA-SOURCES.md), with
  their checksums. Building the full app means getting those downloads and running those scripts
  first; it is a real amount of work, and there is no one-step script for it yet.

The repository expects to sit in a workspace beside `tools/`, `fonts/` and `data/`;
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) shows the layout. To run the editor in development:

```sh
python3 editor/server.py          # then open the address it prints (it carries this run's token)
```

It listens on 127.0.0.1 only, port 8765 or the next free one.

The elevation model and the active faults are not part of the program: a teacher gets them from the
agencies and adds them (圖資管理, `geomaps/packs.py`). The rivers come with the application, but in
development they are added the same way. For a development workspace, add the downloads kept in `data/raw/` once:

```sh
python3 prep/packs.py add ../data/raw/dem/taiwan_20m_2026.zip ../data/raw/rivers/riverpoly.zip ../data/raw/rivers/rivertrib.zip ../data/raw/fault/fault_4326_v2.json
python3 prep/packs.py status
```

They go to the workspace's `data/packs/` (`CHALKMAP_PACKS` puts them elsewhere). Without them the
editor works, and the contours, rivers and faults say what to add. `CHALKMAP_CARRIED` names a folder laid out
the same way whose rivers are read as the application's own, never added to or removed.

To build the Mac app (`Chalkmap.app` and its zip, in the workspace's `dist/`):

```sh
python3 packaging/build_mac.py --python PATH/TO/unpacked-python-build-standalone
```

[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) covers the Mac shell, the build, the page tests, taking a new
engine version, every module, and the recipe format. [docs/RELEASING.md](docs/RELEASING.md) is the
release checklist.

## Tests

```sh
python3 -m unittest discover -s tests -t .
node --test tests/js/*.test.mjs
python3 tests/page/run.py         # the page's flows in the real web view: macOS, the Swift compiler and the workspace
```

The first two need no engine and no data files: recipe checking, coordinate conversion, contour
tracing, sheet layout, the server's guards and the page's own logic. The page tests run each flow in
the Mac shell's web view.

## Data and licences

- The code is under the [Apache License 2.0](LICENSE); see also [NOTICE](NOTICE).
- The data keeps its own licences. Almost all of it is Taiwan's open government data under the
  Open Government Data License, version 1.0, which asks for attribution; the world's borders are
  Natural Earth (public domain). [DATA-SOURCES.md](DATA-SOURCES.md) lists every data set with its
  agency, official name, data.gov.tw number, edition, licence, checksum and what was done to it.
- **Every map prints its sources.** The source line under a map cannot be switched off; please keep it
  when you use a map elsewhere.
- The bundled fonts are under the SIL Open Font License 1.1, the engine under Apache-2.0 and Python
  under the PSF licence. The app's `licenses/` folder (Help → 資料來源與授權) has every text.
- The agencies do not endorse this program or its maps.

## Security

Please report vulnerabilities privately; see [SECURITY.md](SECURITY.md).

## Contributing

Bug reports and ideas are welcome as issues. See [CONTRIBUTING.md](CONTRIBUTING.md) for running the
tests, commit messages, and the rules for data.
