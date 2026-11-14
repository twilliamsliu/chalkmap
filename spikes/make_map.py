#!/usr/bin/env python3
"""Draw the county population density map with a chosen font, palette and territory mode.

Spike for the feasibility check: it shows which knobs rustgis-cli 0.6.0 exposes. The real tool
will translate a recipe into these commands in its own layer.

  make_map.py OUT.png [--font NAME] [--palette NAME] [--mode main|full|inset] [--hide REGION ...]

The legend is drawn from rectangles and text, not the engine's legend element: that element takes
no font, so its Chinese text falls back to a Simplified Chinese face.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
CLI = WORKSPACE / "tools/rustgis-cli-0.6.0-macos-aarch64/rustgis-cli"
FONT_HOME = WORKSPACE / "fonts/home"          # the engine scans $HOME/Library/Fonts
DATA = WORKSPACE / "data/work/territory/county_regions.geojson"
MARKERS = WORKSPACE / "data/work/territory/island_markers.geojson"
MARKER_LAYER = "離島位置"
HIGHLIGHT_LAYER = "選取的縣市"
HIGHLIGHT_COLOUR = "#666666"
WHITE = "#ffffff"
LAYER = "人口密度"
LEGEND_TITLE = "人口密度（人／平方公里）"
BREAKS = [200, 500, 1000, 2000]
CLASS_LABELS = ["未滿 200", "200 – 499", "500 – 999", "1,000 – 1,999", "2,000 以上"]

# Light to dark. ColorBrewer 2.0 five-class schemes (Apache-2.0, colorbrewer2.org) and viridis (CC0).
PALETTES = {
    "橘紅": ["#fef0d9", "#fdcc8a", "#fc8d59", "#e34a33", "#b30000"],
    "黃褐": ["#ffffd4", "#fed98e", "#fe9929", "#d95f0e", "#993404"],
    "藍": ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"],
    "綠": ["#edf8e9", "#bae4b3", "#74c476", "#31a354", "#006d2c"],
    "紫": ["#f2f0f7", "#cbc9e2", "#9e9ac8", "#756bb1", "#54278f"],
    "黃綠藍": ["#ffffcc", "#a1dab4", "#41b6c4", "#2c7fb8", "#253494"],
    "色盲友善": ["#fde725", "#5dc863", "#21908d", "#3b528b", "#440154"],
    "灰階": ["#f7f7f7", "#cccccc", "#969696", "#636363", "#252525"],
}

MODES = ["main", "inset", "full"]
EXTENT_MAIN = [119.2, 21.7, 122.3, 25.5]      # main island and Penghu
EXTENT_INSET = [119.2, 21.7, 123.5, 25.5]     # the same, with sea on the east for inset frames
# [west, south, east, north] of each region's polygons, for fitting a "full" map to what it shows.
REGION_BOUNDS = {
    "臺灣本島": [119.997, 21.756, 122.109, 25.633], "澎湖": [119.314, 23.187, 119.727, 23.811],
    "金門": [118.138, 24.160, 118.506, 24.534], "烏坵": [119.443, 24.978, 119.479, 25.000],
    "馬祖": [119.909, 25.941, 120.512, 26.385], "釣魚臺列嶼": [123.458, 25.720, 124.561, 25.929],
    "東沙群島": [116.707, 20.697, 116.735, 20.710], "南沙群島": [114.359, 10.371, 114.371, 10.380],
}
EXTENT_MARGIN = 0.06                          # of the extent's width and height, on each side
LAST_PUBLICATION_ELEMENT = 16                 # layout.publication creates elements 1..16
MAP_FRAME_ELEMENT = 1
# layout.publication only creates a title or subtitle element when given text, which would shift every
# later element id. An empty one is sent as this and hidden instead.
PLACEHOLDER = "-"
ENGINE_LEGEND_ELEMENTS = [3, 4]               # its box and the legend itself
TEXT_ELEMENTS = [9, 10, 12, 13, 15, 16]       # title, subtitle, footer headings and bodies
# What a teacher can leave off the sheet, and the publication elements each one is made of.
# "grid", "legend" and "labels" are not publication elements and are handled where they are drawn.
OPTIONAL_ELEMENTS = {
    "title": [9], "subtitle": [10], "north": [2], "scale": [5, 6, 7], "frame": [8],
    "sources": [11, 12, 13], "reference": [14, 15, 16], "grid": [], "legend": [], "labels": [],
}
LEGEND = {"x": 22, "y": 214, "row": 6.5, "swatch_w": 8, "swatch_h": 4.5}
# name, centre [lon, lat], scale denominator
INSETS = [("馬祖", [120.21, 26.165], 2_300_000), ("金門", [118.36, 24.44], 900_000),
          ("東沙群島", [116.72, 20.70], 250_000), ("南沙群島（太平島）", [114.366, 10.377], 60_000)]
INSET_BOX = {"x": 152, "w": 40, "h": 38, "top": 62, "gap": 44}


def grey_palette(lightest: int, darkest: int, classes: int) -> list:
    """Evenly spaced greys from `lightest` to `darkest`, each a percentage of black (0 white, 100 black)."""
    if not 0 <= lightest < darkest <= 100:
        sys.exit("--grey needs LIGHTEST < DARKEST, both from 0 to 100 (percent black)")
    step = (darkest - lightest) / (classes - 1)
    levels = [round(255 * (1 - (lightest + i * step) / 100)) for i in range(classes)]
    return [f"#{v:02x}{v:02x}{v:02x}" for v in levels]


def cmd(name: str, params: dict | None = None) -> list:
    return ["--cmd", name if params is None else f"{name}={json.dumps(params, ensure_ascii=False)}"]


def sql_list(values: list) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in values)


def highlight_commands(counties: list) -> list:
    """The chosen counties copied to a layer of their own, drawn dark over the rest left white."""
    out = cmd("gp.run", {"tool": "exportFeatures", "params": {
        "input": LAYER, "where": f"COUNTYNAME IN ({sql_list(counties)})", "output": HIGHLIGHT_LAYER}})
    out += cmd("layer.color", {"layer": HIGHLIGHT_LAYER, "color": HIGHLIGHT_COLOUR + "ff"})
    out += cmd("layer.outline", {"layer": HIGHLIGHT_LAYER, "color": "#222222", "width": 0.8})
    return out


def layer_commands(font: str, colours: list, hide: list, labels: bool, only: list, label_field: str,
                   blank: bool) -> list:
    out = cmd("layer.rename", {"layer": DATA.stem, "name": LAYER})
    clauses = ([f"REGION NOT IN ({sql_list(hide)})"] if hide else []) + \
              ([f"COUNTYNAME IN ({sql_list(only)})"] if only else [])
    if clauses:
        out += cmd("layer.definitionQuery", {"layer": LAYER, "where": " AND ".join(clauses)})
    out += cmd("layer.symbology", {"layer": LAYER, "type": "graduated", "field": "density",
                                   "method": "manual", "breaks": BREAKS, "ramp": "Greys"})
    for index, colour in enumerate(colours):
        out += cmd("layer.classStyle", {"layer": LAYER, "index": index, "color": colour + "ff"})
    out += cmd("layer.outline", {"layer": LAYER, "color": "#333333" if blank else "#555555", "width": 0.6})
    if blank:
        out += cmd("layer.noFill", {"layer": LAYER})
    out += cmd("labels.field", {"layer": LAYER, "field": label_field})
    out += cmd("labels.enable", {"layer": LAYER, "on": labels})
    out += cmd("labels.style", {"layer": LAYER, "size": 10, "halo": True, "font": font})
    out += cmd("labels.placement", {"layer": LAYER, "position": "auto", "callout": True})
    out += cmd("map.basemap", {"name": "blank"})
    out += cmd("map.projection", {"type": "EPSG:3826"})
    return out


def full_extent(hide: list) -> list:
    """The extent of the regions a "full" map shows, with a margin."""
    shown = [b for region, b in REGION_BOUNDS.items() if region not in hide]
    west, south = min(b[0] for b in shown), min(b[1] for b in shown)
    east, north = max(b[2] for b in shown), max(b[3] for b in shown)
    dx, dy = (east - west) * EXTENT_MARGIN, (north - south) * EXTENT_MARGIN
    return [round(west - dx, 3), round(south - dy, 3), round(east + dx, 3), round(north + dy, 3)]


def marker_commands(hide: list) -> list:
    """Dots for the islets a map of the whole territory draws smaller than a pixel."""
    out = cmd("layer.rename", {"layer": MARKERS.stem, "name": MARKER_LAYER})
    if hide:
        quoted = ", ".join("'" + r.replace("'", "''") + "'" for r in hide)
        out += cmd("layer.definitionQuery", {"layer": MARKER_LAYER, "where": f"REGION NOT IN ({quoted})"})
    out += cmd("layer.marker", {"layer": MARKER_LAYER, "shape": "circle", "size": 5})
    out += cmd("layer.color", {"layer": MARKER_LAYER, "color": "#b30000"})
    return out   # no labels of its own: the polygons under the dots are already labelled with the place name


def legend_commands(font: str, colours: list) -> list:
    """A legend of our own: a title, then one swatch and label per class."""
    box = LEGEND
    out = cmd("layout.addElement", {"kind": "text", "text": LEGEND_TITLE, "size": 9, "bold": True, "font": font,
                                    "x": box["x"], "y": box["y"], "w": 60, "h": 6})
    for row, (colour, label) in enumerate(zip(colours, CLASS_LABELS), start=1):
        y = box["y"] + row * box["row"]
        out += cmd("layout.addElement", {"kind": "rectangle", "fill": colour + "ff", "color": "#555555", "width": 0.5,
                                         "x": box["x"], "y": y, "w": box["swatch_w"], "h": box["swatch_h"]})
        out += cmd("layout.addElement", {"kind": "text", "text": label, "size": 8.5, "font": font,
                                         "x": box["x"] + box["swatch_w"] + 3, "y": y, "w": 45, "h": box["swatch_h"]})
    return out


def inset_commands(font: str, first_element: int) -> list:
    """One small map frame per outlying territory, each framed and captioned."""
    out, element, box = [], first_element, INSET_BOX
    for row, (name, centre, scale) in enumerate(INSETS):
        y = box["top"] + row * box["gap"]
        out += cmd("layout.addFrame", {"x": box["x"], "y": y, "w": box["w"], "h": box["h"]})
        out += cmd("layout.update", {"element": element, "center": centre, "scale": scale, "grid": False})
        out += cmd("layout.addElement", {"kind": "rectangle", "x": box["x"], "y": y, "w": box["w"],
                                         "h": box["h"], "width": 0.6, "color": "#333333"})
        out += cmd("layout.addElement", {"kind": "text", "text": name, "size": 8, "font": font,
                                         "x": box["x"] + 1.5, "y": y + 1.5, "w": box["w"] - 3, "h": 5})
        element += 3
    return out


def layout_commands(args, colours: list) -> list:
    extent = {"main": EXTENT_MAIN, "inset": EXTENT_INSET, "full": full_extent(args.hide)}[args.mode]
    out = cmd("layout.publication", {
        "profile": "a4-portrait", "extent": extent, "title": args.title or PLACEHOLDER, "subtitle": args.subtitle or PLACEHOLDER,
        "sources": "縣市界：內政部國土測繪中心（2025 年 3 月版）　人口：內政部、國家發展委員會",
        "reference": "投影：TWD97 二度分帶（EPSG:3826）", "headings": ["資料來源", "製圖資訊", ""],
        "author": "", "locator": "none"})
    for element in ENGINE_LEGEND_ELEMENTS:
        out += cmd("layout.update", {"element": element, "visible": False})
    for element in TEXT_ELEMENTS:
        out += cmd("layout.update", {"element": element, "font": args.font})
    without = set(args.without) | {name for name in ("title", "subtitle") if not getattr(args, name)}
    for name in sorted(without):
        for element in OPTIONAL_ELEMENTS[name]:
            out += cmd("layout.update", {"element": element, "visible": False})
    if "grid" in without:
        out += cmd("layout.update", {"element": MAP_FRAME_ELEMENT, "grid": False})
    legend = [] if "legend" in without else legend_commands(args.font, colours)
    out += legend
    if args.mode == "inset":
        out += inset_commands(args.font, LAST_PUBLICATION_ELEMENT + len(legend) // 2 + 1)
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--font", default="Noto Sans TC")
    p.add_argument("--palette", choices=list(PALETTES), default="橘紅")
    p.add_argument("--mode", choices=MODES, default="main")
    p.add_argument("--hide", nargs="*", default=[])
    p.add_argument("--title", default="臺灣各縣市人口密度")
    p.add_argument("--subtitle", default="2024 年底")
    p.add_argument("--without", nargs="*", default=[], choices=list(OPTIONAL_ELEMENTS), metavar="ELEMENT",
                   help="leave these off: " + ", ".join(OPTIONAL_ELEMENTS))
    p.add_argument("--only", nargs="*", default=[], metavar="COUNTY", help="draw these counties and no others")
    p.add_argument("--highlight", nargs="*", default=[], metavar="COUNTY",
                   help="shade these counties and leave the rest white (no density colours or legend)")
    p.add_argument("--blank", action="store_true", help="a fill-in map: outlines only, no colours or legend")
    p.add_argument("--number", action="store_true", help="label each county with its number, not its name")
    p.add_argument("--map-only", action="store_true",
                   help="the map alone, no sheet: no border, title, legend, north arrow or scale bar")
    p.add_argument("--grey", nargs=2, type=int, metavar=("LIGHTEST", "DARKEST"),
                   help="greys for photocopying, as percent black, e.g. 5 70; replaces --palette")
    p.add_argument("--dpi", type=int, default=150)
    args = p.parse_args()

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    colours = grey_palette(*args.grey, len(CLASS_LABELS)) if args.grey else PALETTES[args.palette]
    if args.blank:
        args.without = [*args.without, "legend"] + ([] if args.number else ["labels"])
    if args.highlight:
        colours = [WHITE] * len(CLASS_LABELS)
        args.without = [*args.without, "legend"]
    full = args.mode == "full"
    if args.map_only:
        extent = full_extent(args.hide) if full else EXTENT_MAIN
        export = [*cmd("map.zoomToExtent", {"extent": extent}),
                  *cmd("share.exportMap", {"path": str(out), "width": 700, "height": 900, "dpi": args.dpi})]
    else:
        export = [*layout_commands(args, colours), *cmd("layout.export", {"path": str(out), "dpi": args.dpi})]
    command = [str(CLI), "run", "--data", str(DATA), *(["--data", str(MARKERS)] if full else []),
               *(marker_commands(args.hide) if full else []),
               *layer_commands(args.font, colours, args.hide, "labels" not in args.without, args.only,
                               "NUM" if args.number else "LABEL", args.blank),
               *(highlight_commands(args.highlight) if args.highlight else []), *export]
    result = subprocess.run(command, env={**os.environ, "HOME": str(FONT_HOME)}, capture_output=True, text=True)
    warnings = [line.strip() for line in result.stdout.splitlines() if '"warning"' in line]
    for line in [*result.stderr.splitlines(), *warnings]:
        print(line[:220], file=sys.stderr)
    if result.returncode != 0 or warnings:
        sys.exit(f"failed or warned (exit {result.returncode}, {len(warnings)} warnings): {out.name}")


if __name__ == "__main__":
    main()
