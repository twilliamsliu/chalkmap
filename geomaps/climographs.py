"""Climate charts beside the stations on a map of Taiwan: each month's rainfall as a bar and mean temperature
as a line, as textbooks draw them. Every chart has the same scales, so one station can be set against another;
the legend says what they are. Drawn on the sheet, in millimetres, after the map is placed.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from . import sheet

WIDTH, HEIGHT = 25.0, 13.0                    # millimetres of a chart's plot
GAP = 1.6                                     # between the station's dot and its chart
NAME_H, NAME_SIZE = 3.4, 6.0                  # the line naming the station, over its chart
DOT = 1.4
RAIN_TOP = 900.0                              # millimetres of rain a full bar stands for: above the wettest month of any station
TEMP_LOW, TEMP_HIGH = -5.0, 30.0              # degrees the line runs between: 玉山's January to the hottest month
RAIN_COLOUR, TEMP_COLOUR = "#4a90d9", "#d6336c"
GREY_RAIN, GREY_TEMP = "#b0b0b0", "#111111"
TEMP_WIDTH = 0.9                              # points
DEFAULT = ["臺北", "臺中", "高雄", "花蓮", "臺東", "恆春", "阿里山", "澎湖"]


@lru_cache(maxsize=2)
def load(path: Path) -> dict:
    """The stations of prep/stations.py's file, by name."""
    return {s["name"]: s for s in json.loads(path.read_text(encoding="utf-8"))}


def colours(grey: bool) -> tuple:
    return (GREY_RAIN, GREY_TEMP) if grey else (RAIN_COLOUR, TEMP_COLOUR)


def legend_rows(grey: bool) -> list:
    rain, temperature = colours(grey)
    return [("swatch", rain, f"月雨量（長條，滿格 {RAIN_TOP:,.0f} 公釐）"),
            ("line", temperature, TEMP_WIDTH, f"月均溫（折線，{TEMP_LOW:g}～{TEMP_HIGH:g}°C）")]


def box_for(point: tuple, frame: sheet.Rect) -> sheet.Rect:
    """Where a station's chart (with its name over it) goes: right of the station, else left; kept in the frame."""
    x, y = point
    total_h = NAME_H + HEIGHT
    left = x + GAP if x + GAP + WIDTH <= frame.x + frame.w else x - GAP - WIDTH
    top = min(max(y - total_h / 2, frame.y), frame.y + frame.h - total_h)
    return sheet.Rect(left, top, WIDTH, total_h)


def draw(paper: sheet.Sheet, stations: list, to_page, frame: sheet.Rect, ink: str, grey: bool) -> list:
    """Each station's dot, name and chart. Stations outside the frame are left out. Gives the boxes drawn."""
    rain_colour, temperature_colour = colours(grey)
    boxes = []
    for station in stations:
        x, y = to_page(station["lon"], station["lat"])
        if not (frame.x <= x <= frame.x + frame.w and frame.y <= y <= frame.y + frame.h):
            continue
        paper.shape("ellipse", sheet.Rect(x - DOT / 2, y - DOT / 2, DOT, DOT), fill=ink + "ff", color=ink, width=0.2)
        box = box_for((x, y), frame)
        plot = sheet.Rect(box.x, box.y + NAME_H, WIDTH, HEIGHT)
        paper.box(box, "#ffffffee", ink, 0.25)                   # one white card: the name over the plot
        paper.line(sheet.Rect(box.x, plot.y, WIDTH, 0.01), ink + "66", 0.15)
        paper.text(f"{station['name']}　{sum(station['rain']):,.0f} mm・{sum(station['temperature']) / 12:.1f}°C",
                   sheet.Rect(box.x, box.y + 0.2, WIDTH, NAME_H), size=NAME_SIZE, align="center", color=ink)
        step = WIDTH / 12
        for month, rain in enumerate(station["rain"]):
            height = HEIGHT * min(rain, RAIN_TOP) / RAIN_TOP
            if height > 0.05:
                bar = sheet.Rect(plot.x + month * step + step * 0.15, plot.y + HEIGHT - height, step * 0.7, height)
                paper.box(bar, rain_colour + "ff", rain_colour, 0.1)
        points = [(plot.x + (month + 0.5) * step,
                   plot.y + HEIGHT * (1 - (min(max(t, TEMP_LOW), TEMP_HIGH) - TEMP_LOW) / (TEMP_HIGH - TEMP_LOW)))
                  for month, t in enumerate(station["temperature"])]
        for start, end in zip(points, points[1:]):
            rect = sheet.Rect(min(start[0], end[0]), min(start[1], end[1]), abs(end[0] - start[0]), max(abs(end[1] - start[1]), 0.01))
            paper.note_line(rect, list(start), list(end), temperature_colour, TEMP_WIDTH, False)
        boxes.append(box)
    return boxes
