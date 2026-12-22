# Developing Chalkmap 地理出圖

The README says how to run the editor and the tests. This page is the rest: the Mac shell and the
build, the page tests in detail, taking a new engine, what each module does, and the recipe format.

## The workspace

The repository is meant to sit in a workspace folder that also holds what it does not carry:

```text
workspace/
├── repo/                                   # this repository
├── tools/rustgis-cli-0.6.0-macos-aarch64/  # the engine (rustgis-cli and its licence files)
├── fonts/home/Library/Fonts/               # the font files the engine finds in development
├── fonts/src/<family>/                     # each font with its licence, for the build
└── data/
    ├── raw/                                # the agencies' downloads (DATA-SOURCES.md lists them, with checksums)
    ├── work/                               # what prep/*.py makes from them: the files the program reads
    ├── packs/                              # the data sets added in development (prep/packs.py)
    └── cache/                              # layers cut to a map's area; safe to delete
```

`geomaps/paths.py` says where each file is looked for. None of `tools/`, `fonts/` or `data/` is in the
repository: the engine and fonts come from their own releases, and the data from the agencies, as
DATA-SOURCES.md says.

## Run it as a Mac application

In development, against this checkout:

```sh
swiftc -swift-version 5 -O -target arm64-apple-macos13.0 shell/mac/*.swift -o /tmp/Chalkmap
/tmp/Chalkmap --server editor/server.py
```

The shell in `shell/mac/` gives the editor a window, a menu bar and native open and save panels. It
starts `editor/server.py --hosted` itself and stops it when the window closes. It needs the Swift
compiler from Apple's Command Line Tools and macOS 13 or later.

To build the application a user installs (`Chalkmap.app` and its zip, in the workspace's `dist/`):

```sh
python3 packaging/build_mac.py --python PATH/TO/unpacked-python-build-standalone
```

It compiles the shell, puts Python, the engine, the fonts and the program's own data inside (the
counties, population and countries, and the rivers from the agency's zips in `data/raw/rivers/`, which must
be editions the program knows; never the elevation model or the faults, which the build checks), draws
each template that needs only those once (for its small picture, and to carry the layers that drawing
prepares), declares `.chalkmap` files (and an earlier version's `.geomap`) as the application's own, takes zips, .tifs and folders
dropped on its icon as data to add, and seals the result with an ad hoc signature (no developer
identity). Add `--check OUT.png` when starting the built program from a terminal
(`Chalkmap.app/Contents/MacOS/Chalkmap --check OUT.png`) to have it draw a map, save a picture
of its window and quit. `packaging/安裝說明-Mac.md` is what the user reads.

Recipes are saved as `.chalkmap` files (JSON inside). Files saved as `.geomap` (until 0.18.0) and older `.json` recipes still open.

## Run the tests

```sh
python3 -m unittest discover -s tests -t .
node --test tests/js/*.test.mjs
python3 tests/page/run.py         # the page's flows, in the real web view: needs the workspace and the Swift compiler
```

The first two cover recipe checking, the coordinate conversion, contour tracing, sheet layout and the
translation helpers. The JavaScript tests need nothing else; the Python tests read the prepared data
(`python3 packaging/fetch.py inputs`), and the two that start the server (`test_server_guard`,
`test_server_packs`) need the Mac engine (`python3 packaging/fetch.py engine`) and are skipped without it. Drawing itself is checked by
looking at the output.

`tests/page/` holds the page's flows (starting a map, templates, undo, waiting and calling off, files,
focus mode, preferences, adding data). A file whose text has `// page-test: no data packs` starts with
no data sets added and a cache of its own; `packs.test.js` then adds the river zips from `data/raw/` as
the shell would hand them over. `CHALKMAP_TEST_SLOW=3` stretches every wait three times, for a machine
with nothing prepared yet (the automatic build). Each file is run by the Mac shell (`--page-test`) in the editor page itself,
against this checkout's server; the shell stands aside and the test plays its part. A window comes up
for each file. `helpers.js` is put in front of every test file.
With `--check FILE.png` beside `--page-test`, the shell saves a picture of the page as the script left it:
a way to look at a state of the page that takes steps to reach.

After the page's files the same run acts out the shell's own scenarios (`shell/mac/ShellTest.swift`, run as
`--shell-test NAME`; `--shell-test list` names them): closing the window with and without changes, and the
server ending under it. There the shell does all it always does, and the scenario presses the buttons of its
questions as a user would. `python3 tests/page/run.py shell` runs only these.

## Before taking a new engine

The engine's version is pinned. Before taking another, draw the samples with both and look at what changed:

```sh
python3 prep/samples.py draw /tmp/samples-now
python3 prep/samples.py draw /tmp/samples-new --engine PATH/TO/new/rustgis-cli
python3 prep/samples.py compare /tmp/samples-now /tmp/samples-new      # a diff-NAME.png beside each map that changed
```

Drawing the samples twice with one engine gives the same files: any difference is the engine's.

## Modules

| Path | What it holds |
|---|---|
| `geomaps/recipe.py` | The recipe: defaults, and `normalize`, which completes and checks one |
| `geomaps/translate.py` | Recipe to engine commands, for the map of Taiwan. With `layout.py`, `translate_world.py`, `engine.py` and `sheet.py`, the only code that knows the engine |
| `geomaps/layout.py` | What every sheet holds whatever its base: frame, legend, furniture, notes, titles, sources, names drawn as points |
| `geomaps/translate_world.py` | The world branch of the translation: countries, continents, projections |
| `geomaps/sheet.py` | The printed sheet: title, map frame, legend, insets, built from a blank layout |
| `geomaps/prepare.py` | Layers cut to the map's area ahead of drawing, cached in `data/cache/`; the packaged application carries the templates' own |
| `geomaps/labels.py` | Where a feature's name goes so it stays inside a zoomed or cropped view |
| `geomaps/outlines.py` | County outlines in millimetres of the sheet, so the page can tell which county the pointer is over |
| `geomaps/notes.py` | Words, arrows, lines, boxes and ellipses the user puts on the map: checking them, placing them on the sheet |
| `geomaps/classify.py` | Dividing figures into classes (manual, equal, quantile, natural breaks) |
| `geomaps/numbers.py` | How figures are written (decimals, 萬 and 億, a unit, separators), the classes' names, and labels from a template of {名稱} and {數值} |
| `geomaps/graticule.py` | Latitude and longitude lines as data, for world projections the engine draws none in |
| `geomaps/contours.py` | Contour lines traced from the 20 m elevation GeoTIFF (marching squares) |
| `geomaps/tm.py` | TWD97 TM2 to and from longitude and latitude |
| `geomaps/topology.py` | Polygons thinned without gaps between neighbours: shared borders cut where the neighbours change, each piece thinned once (used when the townships are prepared) |
| `geomaps/relief.py` | Shaded relief: a window of the elevation model, blank outside the area, written as a GeoTIFF that carries its place in its own tags; the area mask by rows, and the GeoTIFF writer the climate maps use too |
| `geomaps/climate.py` | Climate maps: the 1991–2020 normals interpolated between TCCIP's grid points, coloured by class, cut to the area |
| `geomaps/catalog.py` | Data files, fonts, palettes, counties, townships and regions; the figures that come with the program; the overlays (roads, railways, protected areas, hazard zones), each picked by its KIND from a file the program carries; the climate maps' classes |
| `geomaps/packs.py`, `intake.py` | The data sets beyond the core: the elevation model a user adds, the rivers the application carries, and the active faults, withheld in this version (`WITHHELD_PACKS`). Reading a zip, .tif or folder, checking, converting, keeping them with a manifest, all or nothing |
| `geomaps/faults.py` | The agency's active fault layer file made into the file the fault overlays draw, when it is added (withheld in this version: kept for the day the agency publishes the lines) |
| `geomaps/elevation.py` | The ministry's 20 m elevation model rewritten as whole metres in 16-bit integers, as the contour tracer reads it |
| `editor/server.py` | Local HTTP server: the page, `/api/options`, `/api/render`, `/api/export`, `/api/progress` and `/api/cancel` for a drawing or an adding under way, `/api/outlines`, `/api/packs` (and `/add`, `/remove`) |
| `editor/jobs.py`, `editor/host.py` | The drawings under way and the one engine they take turns with; being run by the shell (`--hosted`): the port, the ready line, ending with the shell |
| `editor/static/` | The page, as ES modules. `app.js` starts it and ties the controls and a shell's commands to the rest; `controls.js` builds the tabbed inspector |
| `editor/static/state.js` | The page's elements and everything that changes while it is up, in one object every other module works on |
| `editor/static/store.js`, `events.js` | Changing the recipe (`set`), and the fixed list of topics a module tells of when something changed, for the modules above it to follow (see *The page's layers*) |
| `editor/static/ring.js` | The one pointer of focus mode, and taking its county outlines away: under everything that moves the map or changes the screen |
| `editor/static/draw.js`, `stage.js` | A recipe changing and being drawn, with Undo and Redo; the first screen and the workbench, starting and replacing a map |
| `editor/static/page.js`, `view.js` | The sheet on the desk and its clickable parts; dragging and zooming into a new view |
| `editor/static/mode.js` | The two screens a map is worked on: the canvas (the map alone, filling the desk, with a legend for the screen) and the sheet (排版出圖) |
| `editor/static/papers.js` | What the paper sizes are called, and choosing one (a 16:9 slide is turned wide) |
| `editor/static/colour-vision.js` | Colours as colour-blind eyes see them (Machado et al. 2009): the palettes' marks; `index.html` carries the same matrices as SVG filters for the preview |
| `editor/static/shortcuts.js` | The sheet of keys brought up with ? |
| `editor/static/files.js`, `shell.js` | Saving, exporting, printing, opening; talking to an application shell |
| `editor/static/actions.js`, `status.js`, `looks.js`, `focus.js` | What may be done now; the status line; theme, panel and text size; focus mode |
| `geomaps/templates.py` | Ready-made maps to start from, and the small picture of each |
| `editor/static/gallery.js` | The first screen: the wall of templates and the recent files |
| `editor/static/start.js` | Setting a map up from scratch: a few coarse choices before anything is drawn |
| `editor/static/wait.js` | A drawing that takes a while: its step, the seconds so far, and Cancel |
| `editor/static/notes.js`, `annotate.js`, `tm.js` | Notes on the map: making and dragging them, the handles over the sheet, and the map's projection for telling a point of the sheet as a place |
| `editor/static/csv.js`, `import.js` | Reading a table of figures by county (CSV file or pasted cells), and the dialog that brings them in |
| `editor/static/pointer.js` | Focus mode's pointer: a ring, and the county (or township) under it lit up |
| `editor/static/measure.js`, `measure-math.js` | Measuring in focus mode: points clicked on a map of Taiwan give a distance or an area, shown on screen until kept on the map as notes; the sums in TM2 metres |
| `editor/static/palettes.js` | The user's own palettes: the one used last and those saved on this computer |
| `editor/static/inline.js` | Typing the title or subtitle where it stands on the map |
| `editor/static/thumbs.js` | Small pictures of the recent files, kept in the browser's storage |
| `editor/static/history.js` | Undo and Redo: the recipes before each change |
| `editor/static/packs.js` | The data dialog (where to download each data set, adding, removing), locked templates, and the note beside a map that draws data not added |
| `editor/help.md` | The help a shell shows from its Help menu |
| `editor/terms.md`, `terms.py` | The terms of use (their first line numbers them) and the record of agreeing to them, kept in the user's own folder (`CHALKMAP_STATE` puts it elsewhere) |
| `editor/static/welcome.js`, `tour.js` | The terms asked for on a first launch, and the guided tour; `tests/page/tour.test.js` walks the tour and fails when a step has nothing to show |
| `shell/mac/` | The Mac application shell: splash, window, menu bar, open, save and print panels, recent files |
| `packaging/` | `build_mac.py` builds the Mac application; `make_icon.swift` drew `AppIcon.icns`; the install notes |
| `prep/territory.py` | One-off data preparation: counties split by region (main island, Penghu, Kinmen, Matsu), with population, aging index and dependency ratio joined on |
| `prep/townships.py` | The 368 townships split by region and thinned, with population, density, aging index and dependency ratio from the villages' figures |
| `prep/transport.py`, `prep/nature.py` | The overlays' files: roads and railways with their stations; national parks, protected areas, wetlands, debris flows and landslides |
| `prep/climate.py` | The 1991–2020 climate normals from TCCIP's monthly 5 km grids |
| `prep/world.py` | One-off data preparation: Natural Earth countries with Traditional Chinese names |
| `prep/dem.py` | `geomaps/elevation.py` from the command line |
| `prep/packs.py` | Adding, listing and removing the data sets from the command line (`data/packs/` in development) |
| `prep/samples.py` | Sample maps drawn with one engine and compared with another, pixel by pixel: run before taking a new `rustgis-cli` |
| `LICENSE`, `NOTICE` | Apache-2.0, and the copyright and palette credits |
| `DATA-SOURCES.md` | Every data set, bundled or added by the user: agency, edition, licence, checksum, what was done to it |
| `packaging/licenses/` | Licence texts that go into the application: the libraries compiled into the bundled Python (`python/`), and notes beside a font's own licence (`fonts/`) |
| `packaging/pins.json` | The versions and SHA-256 of the engine and the Python runtime a release is built with |

### The page's layers

The page's modules call downwards only: none imports, directly or through others, a module that imports it.
`tests/js/layers.test.mjs` fails when one does, and names the modules that reach each other. From the top:

1. `app.js`, `tour.js`, `welcome.js`: starting the page, and what goes across all of it.
2. `draw.js`: the recipe being drawn, Undo and Redo. It listens to the topics of `store.js` and does what they call for.
3. The parts of the page: `stage.js`, `files.js`, `focus.js`, `view.js`, `page.js`, `annotate.js`, `looks.js`,
   `packs.js`, `import.js`. A part may import a part under it (`files.js` imports `stage.js`), never one above.
4. `store.js` (with `events.js`): `set()` for changing the recipe, and `tell()` for word of what changed.
   When a part needs something done above it (show the settings again, draw), it tells, and the part above listens.
5. The rest: state, controls, history, waiting, the status line. None of them imports anything above.

A new theme's settings belong in a module of their own that imports `store.js` and the controls, and changes the
recipe with `set()`. It does not import `draw.js`. A topic is added to the list in `store.js`, with what it means.

## The recipe

`geomaps/recipe.py` holds the full default. In short:

```json
{
  "version": 1,
  "base": "taiwan",
  "page": {"size": "a4", "orientation": "portrait"},
  "area": {"counties": ["臺北市", "新北市"], "regions": ["臺灣本島"], "insets": []},
  "view": null,
  "canvas": null,
  "colour": "colour",
  "font": "Noto Sans TC",
  "title": "臺北盆地", "subtitle": "",
  "show": {"title": true, "subtitle": true, "northArrow": true, "scaleBar": true, "legend": true, "sources": true, "locator": false},
  "legend": {"position": "bottom-left", "layout": "vertical", "columns": 1, "note": "", "omit": []},
  "northArrow": {"position": "top-right", "style": "classic", "size": "medium", "colour": "#222222"},
  "scaleBar": {"position": "bottom-right", "style": "alternating", "size": "medium", "units": "auto", "divisions": 0, "colour": "#222222"},
  "locator": {"position": "top-left", "size": "medium"},
  "counties": {"level": "county", "fill": "plain", "palette": "橘紅", "grey": [5, 75], "borders": true, "labels": "name", "template": "{名稱} {數值}", "highlight": []},
  "notes": [{"type": "text", "anchor": "map", "at": [120.957, 23.47], "text": "玉山", "size": 11, "colour": "#222222", "bold": false, "backed": true, "pad": 1.2, "shade": 85}],
  "data": {"source": "density", "values": {}, "title": "", "credit": "", "method": "manual", "classes": 5, "breaks": [200, 500, 1000, 2000],
           "format": {"decimals": -1, "grouping": true, "scale": "", "unit": ""}, "labels": []},
  "contours": {"show": true, "interval": 0, "labels": true},
  "rivers": {"show": true, "tributaries": true, "names": ["淡水河", "基隆河"]},
  "relief": {"show": false},
  "climate": {"show": false, "element": "rain"},
  "overlays": ["highway", "railway", "national_park"]
}
```

- `counties.level` is `"county"` or `"town"` (the 368 townships). `data.source` is `"density"`, `"aging"`, `"dependency"`
  (figures that come with the program, for either level) or `"custom"`; the user's `data.values` name a township in full (`臺北市中正區`).
- `overlays` lists layers of `catalog.OVERLAYS` drawn over the map; `climate` draws rainfall or temperature in place of the counties' colours.
- `area.counties` empty means all 22. `view` null fits the area; otherwise `{"center": [lon, lat], "scale": n}`.
- `canvas` is where the map stands on the canvas, the screen a map is first worked on (`{"center", "scale", "width", "height"}`,
  the size in millimetres it was set at), or null to fit the area. A sheet whose `view` is null shows what the canvas showed.
  `/api/render` draws the canvas when asked with `"canvas": [width, height]`; exports always draw the sheet.
- `data.format` is how figures are written (`geomaps/numbers.py`); `data.labels` the legend's own words for the classes, "" keeping the figures.
  `counties.labels` `"template"` writes `counties.template` on each, {名稱} and {數值} filled in.
- `legend.columns` runs a vertical legend in up to four columns, `legend.note` is a line under it, `legend.omit` the layers kept out of it.
- `show.locator` puts a small map of all Taiwan in the `locator` corner of a Taiwan sheet, a box round what the map shows
  (the engine's second map and its extent indicator). It grows to take in an island the map is of, such as Kinmen. Not on the canvas.
- `counties.fill` `"groups"` colours counties by hand: `counties.groups` is up to 8 `{"name", "colour", "members"}`, each
  listed in the legend by its name (a map by township colours each by its county). A world map's `world.fill` `"groups"`
  takes country codes in `world.groups`. The editor offers presets: Taiwan's five regions, ASEAN, the EU.
- `stops` are a lesson's views, up to 20 `{"name", "center", "scale", "width", "height"}` (the frame's size in millimetres
  when the view was taken, so another frame shows the same ground). Never drawn: focus mode goes through them in order
  with PageDown and PageUp, which a presenter's remote sends.
- `contours.interval` 0 picks an interval for the area's size.
- `base` is `"taiwan"` or `"world"`; a world map reads its own `world` section (continents, projection, centre, fill, labels).
- A recipe never contains engine commands, file paths or layer names.

## Known gaps

- Dragging and zooming on the preview have not been exercised in a real browser session by the author.
- The map frame's own border cannot be hidden (the engine draws it).
- Contours are not smoothed. Names kept in view are not checked against each other for overlap.
- County figures only (the program's population density or the user's own); none for the countries of a world map. Notes on a world map are held on the page, not on the map. No hill shading.
- World maps: the graticule has no degree labels; no sub-national boundaries; where countries are small and close, some names are thinned out.
