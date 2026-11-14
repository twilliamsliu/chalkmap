#!/usr/bin/env python3
"""Verification map 2: the same world in three projections on one sheet, with Tissot circles.

Spike for the feasibility check. Uses the engine's built-in world sample, so it needs no data files.

  make_projection_sheet.py OUT.png [--font NAME] [--no-tissot]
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
FONT_HOME = WORKSPACE / "fonts/home"
SAMPLE_MAP = "World"                          # the map the built-in sample opens with
# map name, projection id, caption
PANELS = [
    (SAMPLE_MAP, "mercator", "麥卡托投影：方向正確，高緯度面積嚴重放大"),
    ("羅賓森", "robinson", "羅賓森投影：面積與形狀都有變形，但整體均衡"),
    ("等積", "equalEarth", "Equal Earth 投影：面積正確，形狀在邊緣變形"),
]
PAGE = {"w": 210, "h": 297, "margin": 14}
TITLE_Y, FIRST_PANEL_Y, PANEL_H, CAPTION_H, PANEL_GAP = 12, 30, 76, 7, 4
FIRST_FRAME_ELEMENT, ELEMENTS_PER_PANEL = 2, 2    # the title is element 1; each panel adds a frame and a caption
GRATICULE_STEP = 30
TISSOT = {"spacing": 30, "radius": 500, "area": "World", "output": "底索變形橢圓"}


def cmd(name: str, params: dict | None = None) -> list:
    return ["--cmd", name if params is None else f"{name}={json.dumps(params, ensure_ascii=False)}"]


def map_commands(tissot: bool) -> list:
    out = cmd("layer.remove", {"layer": ["Cities", "Rivers", "Lakes"]})
    out += cmd("layer.color", {"layer": "Countries", "color": "#d9d2c0ff"})
    out += cmd("layer.outline", {"layer": "Countries", "color": "#777777", "width": 0.3})
    out += cmd("labels.enable", {"layer": "Countries", "on": False})
    out += cmd("map.basemap", {"name": "blank"})
    if tissot:
        out += cmd("gp.run", {"tool": "tissot", "params": TISSOT})
        out += cmd("layer.color", {"layer": TISSOT["output"], "color": "#c0392b99"})
        out += cmd("layer.outline", {"layer": TISSOT["output"], "color": "#8e2a1f", "width": 0.4})
    for name, _, _ in PANELS[1:]:             # copies carry the layers and their styles
        out += cmd("map.duplicate", {"map": SAMPLE_MAP, "name": name})
    for name, projection, _ in PANELS:
        out += cmd("map.activate", {"name": name})
        out += cmd("map.projection", {"type": projection})
    return out


def sheet_commands(font: str) -> list:
    width = PAGE["w"] - 2 * PAGE["margin"]
    out = cmd("layout.new", {"name": "投影對照", "page": "a4", "orientation": "portrait", "template": "blank"})
    out += cmd("layout.addElement", {"kind": "text", "text": "同一個世界，三種投影", "size": 18, "bold": True,
                                     "align": "center", "font": font,
                                     "x": PAGE["margin"], "y": TITLE_Y, "w": width, "h": 10})
    for row, (name, _, caption) in enumerate(PANELS):
        y = FIRST_PANEL_Y + row * (PANEL_H + CAPTION_H + PANEL_GAP)
        frame = FIRST_FRAME_ELEMENT + row * ELEMENTS_PER_PANEL
        out += cmd("layout.addFrame", {"map": name, "x": PAGE["margin"], "y": y, "w": width, "h": PANEL_H})
        out += cmd("layout.frameZoom", {"element": frame, "to": "full"})
        out += cmd("layout.update", {"element": frame, "grid": {"type": "graticule", "step": GRATICULE_STEP}})
        out += cmd("layout.addElement", {"kind": "text", "text": caption, "size": 10, "font": font,
                                         "x": PAGE["margin"], "y": y + PANEL_H + 1, "w": width, "h": CAPTION_H})
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--font", default="Noto Sans TC")
    p.add_argument("--no-tissot", action="store_true")
    p.add_argument("--dpi", type=int, default=150)
    args = p.parse_args()

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    command = [str(CLI), "run", "--sample", *map_commands(not args.no_tissot), *sheet_commands(args.font),
               *cmd("layout.export", {"path": str(out), "dpi": args.dpi})]
    result = subprocess.run(command, env={**os.environ, "HOME": str(FONT_HOME)}, capture_output=True, text=True)
    warnings = [line.strip() for line in result.stdout.splitlines() if '"warning"' in line]
    for line in [*result.stderr.splitlines(), *warnings]:
        print(line[:220], file=sys.stderr)
    if result.returncode != 0 or warnings:
        sys.exit(f"failed or warned (exit {result.returncode}, {len(warnings)} warnings): {out.name}")


if __name__ == "__main__":
    main()
