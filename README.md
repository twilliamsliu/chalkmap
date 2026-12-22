# Chalkmap 地理出圖

[![build](https://github.com/twilliamsliu/chalkmap/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/twilliamsliu/chalkmap/actions/workflows/build.yml)

**English** · [繁體中文](README.zh-TW.md)

Chalkmap (地理出圖) is an offline map maker for people who want to draw their own maps but can't get
into a GIS program right away. Pick a ready-made map or start from a blank one, choose the area, the
figures and the layers, add titles and notes in Traditional Chinese, and print or export a clean sheet
for a report, a handout or a slide. Its focus mode lets you point, mark and measure on screen, for
presenting, walking someone through a map, or teaching.

It uses the open-source [RustGIS](https://github.com/opengeos/RustGIS) as its drawing engine, and was
put together with AI assistance around a few ideas. Everything runs on your own Mac or Windows computer,
from Taiwan's open government data, and every map prints its sources. It is free and open source.

![Chalkmap laying out a map of Taiwan's townships by population density for print, with the layer settings beside it](docs/images/screenshot-layout.png)

<table>
  <tr>
    <td width="33%"><img src="docs/images/screenshot-templates.png" alt="The template wall Chalkmap opens on"></td>
    <td width="33%"><img src="docs/images/screenshot-focus.png" alt="Focus mode: the district under the pointer lit up and named"></td>
    <td width="33%"><img src="docs/images/example-new-taipei-aging-index.png" alt="An exported map: the aging index of New Taipei City's districts"></td>
  </tr>
  <tr>
    <td>Start from a template</td>
    <td>Focus mode for presenting and teaching</td>
    <td>An exported map (New Taipei City's districts by aging index)</td>
  </tr>
</table>

## Features

- **Templates to start from**: population density, blank outline maps for quizzes (空白地圖), contours,
  rivers, transport, national parks and protected areas, annual rainfall, station climographs,
  factories, and the world's countries; or set a map up from scratch.
- **Counties or the 368 townships**, coloured by the figures that come with the program (population
  density, aging index, dependency ratio, factory counts by industry) or by your own, from a CSV file
  or cells pasted from a spreadsheet. Manual, natural-break, quantile or equal-interval classes.
- **Layers**: roads, railways, high-speed rail and metro with stations; national parks, protected areas
  and wetlands; debris-flow and landslide zones; earthquake epicentres; rivers; climate maps; and, once
  you add the elevation data, contours and shaded relief. Drag layers to reorder them.
- **World maps** with several projections, Traditional Chinese country names, and countries coloured by
  group by hand or from presets (ASEAN, the EU); counties can be grouped the same way (Taiwan's five regions).
- **Your own files**: KML/KMZ (for example from Google My Maps), GeoJSON, GPX, zipped shapefiles, or a
  CSV with coordinates (TWD97 too). They are kept inside your map file.
- **Notes on the map**: text, arrows, lines, boxes and circles, including a circle of a given radius in
  kilometres on the ground.
- **A print layout**: A4, A5, B5 or a 16:9 slide, portrait or landscape; legend, north arrow, scale bar and a locator
  map; a black-and-white mode for photocopies; a colour-blind check for each palette.
- **Export and print**: PNG (300 dpi for print), PDF, print, or copy the picture straight into a slide.
- **Focus mode for presenting and teaching**: a pointer ring and the county under it lit up, measuring
  distance and area, and a guided tour of saved views (專注模式導覽) you step through with PageDown and
  PageUp, as a presenter's remote sends.
- The interface and the maps are in Traditional Chinese; maps are saved as `.chalkmap` files (an
  earlier version's `.geomap` files still open).

## Install

Download the one for your system from the [Releases](../../releases) page:

| System | Download | Needs |
|---|---|---|
| Mac | `chalkmap-<version>-mac-arm64.zip` | Apple silicon (M1 or later), macOS 13 or later. Intel Macs are not supported yet |
| Windows | `chalkmap-<version>-windows-x64.zip` | 64-bit Windows 11, or Windows 10 1809 or later |

Each also comes as `…-full.zip`, the program with the data packs that may be passed on (the rivers, for
now), for downloading once.

### Mac

1. Download `chalkmap-<version>-mac-arm64.zip`.
2. **Check the download** (recommended). The release notes give the zip's SHA-256. In Terminal:

   ```sh
   shasum -a 256 ~/Downloads/chalkmap-0.19.0-mac-arm64.zip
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

### Windows

1. Download `chalkmap-<version>-windows-x64.zip` and check its SHA-256 with `Get-FileHash` in PowerShell.
2. Right-click the zip → **Properties** → tick **Unblock**, then **Extract All**. Run it from the
   extracted folder, never from inside the zip.
3. Open the **Chalkmap** folder and double-click `Chalkmap.exe`.
4. **The first time**, Windows SmartScreen says it protected your PC: the program is not code-signed.
   Click **More info** → **Run anyway**; it does not ask again.

The guide in Traditional Chinese is [packaging/安裝說明-Windows.md](packaging/安裝說明-Windows.md).

**Updating from 0.18.0**: 0.18.0 came with the rivers; from 0.19.0 you install them yourself. After
updating, install the river pack once from the data manager.

## Add data packs

The rivers and the elevation data are not part of the program: you install, update and remove them,
and the program never downloads anything. The data manager (**圖資管理**, on the left of the template
wall, or **檔案 → 安裝圖資⋯**) shows each one's download address to copy. Drag the downloaded file into the window; a zip does not need
to be unpacked. The program checks and converts it on your computer and keeps it in its own folder
(Mac: `~/Library/Application Support/Chalkmap/packs`; Windows: `%LOCALAPPDATA%\Chalkmap\packs`), where
updates leave it alone.

| For | Agency | What to look for |
|---|---|---|
| Rivers and their names | 經濟部水利署 (Water Resources Agency) | The Chalkmap river pack on the releases page (about 43 MB, the agency's files unchanged), or data sets **25781** and **25780** on data.gov.tw |
| Contours and shaded relief | 內政部地政司 (Department of Land Administration, Ministry of the Interior) | 全臺灣20公尺網格數值地形模型DTM資料, data set **178729** on data.gov.tw: the whole-island file (不分幅), a zip of about 250 MB |

To download once, the releases page also has a full download: the program and the data packs that may be
passed on; unpack it and drag the packs into the data manager. An edition the program does not know is accepted after a warning
if it passes the checks, and the map's source line then names the edition you added.

**Active faults are not offered in this version.** The Geological Survey and Mining Management Agency's
active fault lines can only be viewed on its website: there is no download, and no licence clearly
covers passing them on. A map file with active faults still opens; the faults are just not drawn. If
you have a fault line file of your own, you can add it to a map as one of your own files.

## What it does and does not do

- **It runs entirely on your computer.** The window talks to a small local server that listens on
  127.0.0.1 only and accepts only requests carrying a token made fresh at each launch, so other
  computers, other programs and web pages cannot use it.
- **No telemetry, no account, nothing uploaded.** Your maps, your figures and your files stay where you
  save them.
- **No network access.** The only time anything goes online is when you click an external link, which
  opens in your own browser.
- It writes only to the places you save to and to its own folder (Mac:
  `~/Library/Application Support/Chalkmap`; Windows: `%LOCALAPPDATA%\Chalkmap`): your agreement to
  the terms, the cache, the data you installed, and a log, `editor.log`, that never leaves your computer.
- Its maps are for reference. They are not a legal record of boundaries, land or river areas.

## Build from source

What it takes (the Mac app on a Mac with Apple silicon; the Windows program on Windows, macOS or Linux):

- **Python 3.9 or later.** The program uses the standard library only; there is nothing to install
  with pip.
- **The engine**, [RustGIS](https://github.com/opengeos/RustGIS) `rustgis-cli` **0.6.0**, unmodified.
  Its version and SHA-256 are pinned in [`packaging/pins.json`](packaging/pins.json).
- **For the Mac app**: the Swift compiler from Apple's Command Line Tools, and a relocatable CPython
  from [python-build-standalone](https://github.com/astral-sh/python-build-standalone), also pinned in
  `packaging/pins.json`.
- **For the Windows program**: the .NET SDK 10 (the shell in `shell/windows/`, C# with WebView2), and
  the Windows builds of CPython and RustGIS, pinned in `packaging/pins.json`.
- **The fonts** (Noto Sans TC, Noto Serif TC, LXGW WenKai TC, jf open 粉圓, Iansui), from their own
  releases.
- **The data.** The repository holds no map data. The files the program reads are made by the scripts
  in `prep/` from the agencies' own downloads listed in [DATA-SOURCES.md](DATA-SOURCES.md). The prepared
  files, the river zips and the fonts are published as one archive with every file's SHA-256 (the
  release `build-inputs-2026.12`); `python3 packaging/fetch.py` downloads it, the engine and Python,
  checks each against `packaging/pins.json`, and lays out the workspace.

The repository expects to sit in a workspace beside `tools/`, `fonts/` and `data/`;
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) shows the layout. To run the editor in development:

```sh
python3 editor/server.py          # then open the address it prints (it carries this run's token)
```

It listens on 127.0.0.1 only, port 8765 or the next free one.

The elevation model and the rivers are not part of the program: the user installs, updates and removes
them (圖資管理, `geomaps/packs.py`), the rivers from a Chalkmap data pack (`packaging/build_packs.py`) or
the agency's own zips. The active faults are withheld in this version (`WITHHELD_PACKS` in `geomaps/packs.py`): their
file is refused, and a map that asks for them is drawn without them. For a development workspace, add
the downloads kept in `data/raw/` once:

```sh
python3 prep/packs.py add ../data/raw/dem/taiwan_20m_2026.zip ../data/raw/rivers/riverpoly.zip ../data/raw/rivers/rivertrib.zip
python3 prep/packs.py status
```

They go to the workspace's `data/packs/` (`CHALKMAP_PACKS` puts them elsewhere). Without them the
editor works, and the contours and rivers say what to add.

To build the programs (in the workspace's `dist/`):

```sh
python3 packaging/build_mac.py --python PATH/TO/unpacked-python-build-standalone   # Chalkmap.app and its zip
python3 packaging/build_windows.py                                                  # Chalkmap\Chalkmap.exe and its zip
python3 packaging/build_packs.py                                                    # the river data pack
```

Every push is built on macOS and Windows by GitHub Actions (`.github/workflows/build.yml`), from the
repository and the pinned downloads alone: the Python and JavaScript tests run on both, and each built program
is started once to draw a map. The page tests are run on a Mac before every release
([docs/RELEASING.md](docs/RELEASING.md)). A tag `v*` attaches both programs, their full downloads, their
SHA-256 and a provenance attestation to the release.

[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) covers the Mac shell, the build, the page tests, taking a new
engine version, every module, and the recipe format. [docs/RELEASING.md](docs/RELEASING.md) is the
release checklist.

## Tests

```sh
python3 -m unittest discover -s tests -t .
node --test tests/js/*.test.mjs
python3 tests/page/run.py         # the page's flows in the real web view: macOS, the Swift compiler and the workspace
```

The JavaScript tests need nothing else. The Python tests read the prepared data, so run
`python3 packaging/fetch.py inputs` once first (it lays out `data/` and `fonts/` beside the repository; about
90 MB); two of them, the server's guards and its packs, also start the server, which needs the Mac engine
(`python3 packaging/fetch.py engine`), so without it (on Windows or Linux) those two are skipped. The page tests
run each flow in the Mac shell's web view.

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
