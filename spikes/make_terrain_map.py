#!/usr/bin/env python3
"""Contour and river maps: Taiwan contours, Taipei contours, rivers of New Taipei and Taipei.

Spike for the feasibility check. Unlike make_map.py this builds its own sheet from a blank layout
(no layout.publication), so every element is one this script added and numbered itself.

  make_terrain_map.py taiwan-contours|taipei-contours|rivers OUT.png
      [--font NAME] [--grey] [--page a4|a5|WxH] [--landscape] [--extent W S E N]
      [--no-borders] [--no-county-names] [--river-names NAME ... | --no-river-names]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
CLI = WORKSPACE / "tools/rustgis-cli-0.6.0-macos-aarch64/rustgis-cli"
FONT_HOME = WORKSPACE / "fonts/home"
WORK = WORKSPACE / "data/work"
COUNTIES = WORK / "territory/county_regions.geojson"
AREA = "範圍"                                   # the polygons a map is about; everything is clipped to them
MAIN_ISLAND = "臺灣本島"

PAGES = {"a4": (210, 297), "a5": (148, 210)}  # millimetres, portrait
EARTH_RADIUS = 6371000.0
MARGIN, TITLE_H, SUBTITLE_H, FOOTER_H, LEGEND_ROW = 12, 11, 7, 9, 6.5

SOURCE_BOUNDARY = "行政界：內政部國土測繪中心（2025 年 3 月版）"
SOURCE_DTM = "高程：內政部 20 公尺網格數值地形模型"
SOURCE_RIVERS = "河川：經濟部水利署"
MAIN_RIVERS = ["淡水河", "基隆河", "新店溪", "大漢溪", "景美溪", "三峽溪", "北勢溪", "南勢溪", "翡翠水庫"]

MAPS = {
    "taiwan-contours": {
        "title": "臺灣等高線圖", "subtitle": "等高距 500 公尺",
        "where": f"REGION = '{MAIN_ISLAND}'", "contours": WORK / "contours/taiwan_500m.geojson",
        "legend": [("index", "計曲線（每 1,000 公尺）"), ("contour", "首曲線（每 500 公尺）")],
        "sources": [SOURCE_BOUNDARY, SOURCE_DTM], "label_size": 6,
    },
    "taipei-contours": {
        "title": "臺北市等高線圖", "subtitle": "等高距 50 公尺，盆地另加 10、20 公尺",
        "where": f"COUNTYNAME = '臺北市' AND REGION = '{MAIN_ISLAND}'", "contours": WORK / "contours/taipei_50m.geojson",
        "legend": [("index", "計曲線（每 250 公尺）"), ("contour", "首曲線（每 50 公尺）"),
                   ("supplementary", "助曲線（10、20 公尺）")],
        "sources": [SOURCE_BOUNDARY, SOURCE_DTM], "label_size": 8,
    },
    "rivers": {
        "title": "新北市與臺北市河川圖", "subtitle": "",
        "where": f"COUNTYNAME IN ('新北市', '臺北市') AND REGION = '{MAIN_ISLAND}'",
        "rivers": (WORK / "rivers/riverpoly.shp", WORK / "rivers/riverlin.shp"),
        "legend": [("channel", "主要河道"), ("tributary", "支流")],
        "sources": [SOURCE_BOUNDARY, SOURCE_RIVERS], "label_size": 9,
    },
}
COLOURS = {
    False: {"land": "#f6f1e4", "border": "#555555", "text": "#1f2a44",
            "contour": "#a0703c", "index": "#6b4423", "supplementary": "#c9a77c",
            "channel": "#1b5fa8", "tributary": "#8ec5ea"},
    True: {"land": "#ffffff", "border": "#222222", "text": "#111111",
           "contour": "#8a8a8a", "index": "#222222", "supplementary": "#b5b5b5",
           "channel": "#333333", "tributary": "#a8a8a8"},
}
LINE_WIDTHS = {"contour": 0.35, "index": 0.9, "supplementary": 0.3, "tributary": 0.45, "channel": 1.8}
DASHES = {"supplementary": [3, 2]}
CONTOUR_KINDS = [(2, "supplementary", "助曲線"), (0, "contour", "首曲線"), (1, "index", "計曲線")]


def cmd(name: str, params: dict | None = None) -> list:
    return ["--cmd", name if params is None else f"{name}={json.dumps(params, ensure_ascii=False)}"]


def sql_list(values: list) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in values)


def gp(tool: str, **params) -> list:
    return cmd("gp.run", {"tool": tool, "params": params})


def stroke(kind: str, colours: dict) -> dict:
    return {"color": colours[kind], "width": LINE_WIDTHS[kind], **({"dash": DASHES[kind]} if kind in DASHES else {})}


def area_commands(spec: dict, colours: dict, font: str, borders: bool, names: bool) -> list:
    """The polygons the map is about, as a layer of their own; merged into one outline without borders."""
    out = gp("exportFeatures", input=COUNTIES.stem, where=spec["where"], output="各縣市")
    out += cmd("layer.remove", {"layer": COUNTIES.stem})
    out += gp("dissolve", input="各縣市", output=AREA)           # the outline everything is clipped to
    out += cmd("layer.color", {"layer": AREA, "color": colours["land"] + "ff"})
    out += cmd("layer.outline", {"layer": AREA, "color": colours["border"], "width": 0.8})
    if not borders and not names:
        return out + cmd("layer.remove", {"layer": "各縣市"})
    out += cmd("layer.noFill", {"layer": "各縣市"})
    out += cmd("layer.outline", {"layer": "各縣市", "color": colours["border"] + ("ff" if borders else "00"),
                                 "width": 0.6})
    if names:
        out += cmd("labels.field", {"layer": "各縣市", "field": "COUNTYNAME"})
        out += cmd("labels.enable", {"layer": "各縣市", "on": True})
        out += cmd("labels.style", {"layer": "各縣市", "size": 14, "bold": True, "color": colours["text"],
                                    "halo": True, "haloWidth": 2, "font": font})
        out += cmd("labels.placement", {"layer": "各縣市", "showAll": True})
    return out


def contour_commands(spec: dict, colours: dict, font: str) -> list:
    """Contours clipped to the area: supplementary dashed, index heavier, both labelled with their height."""
    source = spec["contours"].stem
    out = gp("clip", input=source, clip=AREA, output="等高線") + cmd("layer.remove", {"layer": source})
    kinds = [k for k in CONTOUR_KINDS if any(kind == k[1] for kind, _ in spec["legend"])]
    for value, kind, layer in kinds:
        out += gp("exportFeatures", input="等高線", where=f"INDEX = {value}", output=layer)
        out += cmd("layer.lineStrokes", {"layer": layer, "strokes": [stroke(kind, colours)]})
        if kind == "contour":
            continue
        out += cmd("labels.field", {"layer": layer, "field": "LABEL"})
        out += cmd("labels.enable", {"layer": layer, "on": True})
        out += cmd("labels.style", {"layer": layer, "size": spec["label_size"] - (kind == "supplementary"),
                                    "color": colours["index"], "halo": True, "font": font})
        out += cmd("labels.placement", {"layer": layer, "position": "parallel"})
    return out + cmd("layer.remove", {"layer": "等高線"})


def river_commands(spec: dict, colours: dict, font: str, named: list) -> list:
    """Main channels (polygons, dark and heavy) over tributaries (lines, light and thin)."""
    channels, tributaries = (path.stem for path in spec["rivers"])
    out = gp("clip", input=tributaries, clip=AREA, output="支流") + gp("clip", input=channels, clip=AREA, output="河道片段")
    # A river is hundreds of polygons in the source; merged by name it is labelled once, not on every piece.
    out += gp("dissolve", input="河道片段", field="RIVER_NAME", output="河道")
    out += cmd("layer.remove", {"layer": [channels, tributaries, "河道片段"]})
    out += cmd("layer.lineStrokes", {"layer": "支流", "strokes": [stroke("tributary", colours)]})
    out += cmd("layer.color", {"layer": "河道", "color": colours["channel"] + "ff"})
    out += cmd("layer.outline", {"layer": "河道", "color": colours["channel"], "width": 0.5})
    if named:
        out += gp("exportFeatures", input="河道", where=f"RIVER_NAME IN ({sql_list(named)})", output="標名的河")
        out += cmd("layer.noFill", {"layer": "標名的河"})
        out += cmd("layer.outline", {"layer": "標名的河", "color": colours["channel"] + "00", "width": 0})
        out += cmd("labels.field", {"layer": "標名的河", "field": "RIVER_NAME"})
        out += cmd("labels.enable", {"layer": "標名的河", "on": True})
        out += cmd("labels.style", {"layer": "標名的河", "size": spec["label_size"], "bold": True,
                                    "color": colours["channel"], "halo": True, "haloWidth": 2, "font": font})
        out += cmd("labels.placement", {"layer": "標名的河", "showAll": True})
    return out


class Sheet:
    """A blank layout. It numbers the elements it adds, since the engine addresses them by number."""

    def __init__(self, font: str, width: float, height: float):
        self.font, self.count, self.width, self.height = font, 0, width, height
        # Without an orientation the engine lays a custom size on its side (210 x 297 comes out 297 x 210).
        self.commands = cmd("layout.new", {"name": "圖", "width": width, "height": height, "template": "blank",
                                           "orientation": "landscape" if width > height else "portrait"})

    def add(self, command: str, params: dict) -> int:
        self.commands += cmd(command, params)
        self.count += 1
        return self.count

    def text(self, text: str, x: float, y: float, w: float, h: float, **style) -> int:
        return self.add("layout.addElement", {"kind": "text", "text": text, "font": self.font,
                                              "x": x, "y": y, "w": w, "h": h, **style})


def fit(extent: list, frame_w: float, frame_h: float) -> dict:
    """The centre and scale at which a frame of this size (mm) just holds the extent (degrees).

    The engine fits a frame to a layer or to the map view, not to an extent, so the crop is worked
    out here. Distances use a sphere, which is within a percent at these sizes.
    """
    west, south, east, north = extent
    centre = [(west + east) / 2, (south + north) / 2]
    width_m = math.radians(east - west) * EARTH_RADIUS * math.cos(math.radians(centre[1]))
    height_m = math.radians(north - south) * EARTH_RADIUS
    scale = max(width_m / (frame_w / 1000), height_m / (frame_h / 1000))
    return {"center": centre, "scale": round(scale)}


def sheet_commands(spec: dict, colours: dict, font: str, page: tuple, extent: list | None) -> list:
    """Title, map frame, north arrow, scale bar, legend and sources, laid out from the page size."""
    sheet = Sheet(font, *page)
    inner = sheet.width - 2 * MARGIN
    y = MARGIN
    sheet.text(spec["title"], MARGIN, y, inner, TITLE_H, size=20 if sheet.width >= 200 else 15, bold=True, align="center")
    y += TITLE_H
    if spec["subtitle"]:
        sheet.text(spec["subtitle"], MARGIN, y, inner, SUBTITLE_H, size=10, align="center")
        y += SUBTITLE_H
    y += 3
    frame_h = sheet.height - y - MARGIN - FOOTER_H
    frame = sheet.add("layout.addFrame", {"x": MARGIN, "y": y, "w": inner, "h": frame_h})
    if extent:
        sheet.commands += cmd("layout.update", {"element": frame, "grid": False, **fit(extent, inner, frame_h)})
    else:
        sheet.commands += cmd("layout.frameZoom", {"element": frame, "to": "layer", "layer": AREA})
        sheet.commands += cmd("layout.update", {"element": frame, "grid": False})
    sheet.add("layout.addElement", {"kind": "northArrow", "frame": frame,
                                    "x": sheet.width - MARGIN - 14, "y": y + 3, "w": 9, "h": 13})
    sheet.add("layout.addElement", {"kind": "scaleBar", "frame": frame,
                                    "x": sheet.width - MARGIN - 62, "y": y + frame_h - 13, "w": 56, "h": 10})
    legend_y = y + frame_h - 5 - LEGEND_ROW * len(spec["legend"])
    for row, (kind, label) in enumerate(spec["legend"]):
        row_y = legend_y + row * LEGEND_ROW
        sheet.add("layout.addElement", {"kind": "line", "dir": "horizontal", "color": colours[kind],
                                        "width": max(LINE_WIDTHS[kind] * 1.5, 0.8),
                                        "x": MARGIN + 4, "y": row_y + 2, "w": 12, "h": 1})
        sheet.text(label, MARGIN + 19, row_y, 70, LEGEND_ROW - 1, size=9)
    sheet.text("資料來源　" + "　".join(spec["sources"]), MARGIN, y + frame_h + 2, inner, FOOTER_H - 2, size=7)
    return sheet.commands


def page_size(name: str, landscape: bool) -> tuple:
    """A named page or WIDTHxHEIGHT in millimetres."""
    if name in PAGES:
        width, height = PAGES[name]
    else:
        try:
            width, height = (float(v) for v in name.lower().split("x"))
        except ValueError:
            sys.exit(f"--page: expected one of {', '.join(PAGES)} or WIDTHxHEIGHT in mm, got {name!r}")
    return (max(width, height), min(width, height)) if landscape else (width, height)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("map", choices=list(MAPS))
    p.add_argument("out")
    p.add_argument("--font", default="Noto Sans TC")
    p.add_argument("--grey", action="store_true", help="black and grey on white, for photocopying")
    p.add_argument("--page", default="a4", help="a4, a5, or WIDTHxHEIGHT in millimetres")
    p.add_argument("--landscape", action="store_true")
    p.add_argument("--extent", nargs=4, type=float, metavar=("W", "S", "E", "N"),
                   help="crop the map to these longitudes and latitudes instead of showing the whole area")
    p.add_argument("--no-borders", action="store_true", help="no county boundaries inside the area")
    p.add_argument("--no-county-names", action="store_true")
    p.add_argument("--river-names", nargs="*", default=MAIN_RIVERS, metavar="NAME")
    p.add_argument("--no-river-names", action="store_true")
    p.add_argument("--title")
    p.add_argument("--dpi", type=int, default=150)
    args = p.parse_args()

    spec, colours = {**MAPS[args.map]}, COLOURS[args.grey]
    if args.title is not None:
        spec["title"] = args.title
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    is_rivers = "rivers" in spec
    data = [COUNTIES, *(spec["rivers"] if is_rivers else [spec["contours"]])]
    named = [] if args.no_river_names else args.river_names
    layers = river_commands(spec, colours, args.font, named) if is_rivers else contour_commands(spec, colours, args.font)
    names = is_rivers and not args.no_county_names           # contour maps cover one county or the whole island
    command = [str(CLI), "run", *(arg for path in data for arg in ("--data", str(path))),
               *area_commands(spec, colours, args.font, not args.no_borders, names), *layers,
               *cmd("map.basemap", {"name": "blank"}), *cmd("map.projection", {"type": "EPSG:3826"}),
               *sheet_commands(spec, colours, args.font, page_size(args.page, args.landscape), args.extent),
               *cmd("layout.export", {"path": str(out), "dpi": args.dpi})]
    result = subprocess.run(command, env={**os.environ, "HOME": str(FONT_HOME)}, capture_output=True, text=True)
    warnings = [line.strip() for line in result.stdout.splitlines() if '"warning"' in line]
    for line in [*result.stderr.splitlines(), *warnings]:
        print(line[:220], file=sys.stderr)
    if result.returncode != 0 or warnings:
        sys.exit(f"failed or warned (exit {result.returncode}, {len(warnings)} warnings): {out.name}")


if __name__ == "__main__":
    main()
