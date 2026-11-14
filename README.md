# geo-teacher-maps

A map-making tool for geography teachers in Taiwan. A **recipe** (plain JSON) says what map is wanted;
this code turns it into a picture by driving `rustgis-cli`. The editor is a local web page that edits
a recipe and shows the engine's own drawing as the preview.

Status: prototype. It runs only where the workspace around this repo exists (the engine in `tools/`,
fonts in `fonts/`, data in `data/`); see the workspace `CLAUDE.md` and `progress.md`.

## Run the editor

```sh
python3 editor/server.py          # then open http://127.0.0.1:8765/
```

Standard library only, Python 3.9 or later; nothing to install. The server listens on 127.0.0.1 only.

## Run the tests

```sh
python3 -m unittest discover -s tests -t .
```

The tests cover the parts that need no engine and no data files: recipe checking, the coordinate
conversion, contour tracing, sheet layout and the translation helpers. Drawing itself is checked by
looking at the output.

## Layout

| Path | What it holds |
|---|---|
| `geomaps/recipe.py` | The recipe: defaults, and `normalize`, which completes and checks one |
| `geomaps/translate.py` | Recipe to engine commands. With `engine.py` and `sheet.py`, the only code that knows the engine |
| `geomaps/translate_world.py` | The world branch of the translation: countries, continents, projections |
| `geomaps/sheet.py` | The printed sheet: title, map frame, legend, insets, built from a blank layout |
| `geomaps/prepare.py` | Layers cut to the map's area ahead of drawing, cached in `data/cache/` |
| `geomaps/labels.py` | Where a feature's name goes so it stays inside a zoomed or cropped view |
| `geomaps/graticule.py` | Latitude and longitude lines as data, for world projections the engine draws none in |
| `geomaps/contours.py` | Contour lines traced from the 20 m elevation GeoTIFF (marching squares) |
| `geomaps/tm.py` | TWD97 TM2 to and from longitude and latitude |
| `geomaps/catalog.py` | Data files, fonts, palettes, counties and regions |
| `editor/server.py` | Local HTTP server: the page, `/api/options`, `/api/render`, `/api/export` |
| `editor/static/` | The page: `app.js` (state, preview, pan and zoom), `controls.js` (the settings rail) |
| `editor/static/start.js` | The start card: a few coarse choices before anything is drawn |
| `prep/world.py` | One-off data preparation: Natural Earth countries with Traditional Chinese names |
| `spikes/` | Scripts from the feasibility check. Superseded by `geomaps/`; kept for the record |

## The recipe

`geomaps/recipe.py` holds the full default. In short:

```json
{
  "version": 1,
  "base": "taiwan",
  "page": {"size": "a4", "orientation": "portrait"},
  "area": {"counties": ["臺北市", "新北市"], "regions": ["臺灣本島"], "insets": []},
  "view": null,
  "colour": "colour",
  "font": "Noto Sans TC",
  "title": "臺北盆地", "subtitle": "",
  "show": {"title": true, "subtitle": true, "northArrow": true, "scaleBar": true, "legend": true, "sources": true},
  "counties": {"fill": "plain", "palette": "橘紅", "grey": [5, 75], "borders": true, "labels": "name", "highlight": []},
  "contours": {"show": true, "interval": 0, "labels": true},
  "rivers": {"show": true, "tributaries": true, "names": ["淡水河", "基隆河"]}
}
```

- `area.counties` empty means all 22. `view` null fits the area; otherwise `{"center": [lon, lat], "scale": n}`.
- `contours.interval` 0 picks an interval for the area's size.
- `base` is `"taiwan"` or `"world"`; a world map reads its own `world` section (continents, projection, centre, fill, labels).
- A recipe never contains engine commands, file paths or layer names.

## Known gaps

- Dragging and zooming on the preview have not been exercised in a real browser session by the author.
- The map frame's own border cannot be hidden (the engine draws it).
- Contours are not smoothed. Names kept in view are not checked against each other for overlap.
- Only population density as county data; no free text on the map; no hill shading.
- World maps: the graticule has no degree labels; no sub-national boundaries; where countries are small and close, some names are thinned out.
