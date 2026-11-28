"""Climate maps: the 1991–2020 normals on TCCIP's 5 km grid (prep/climate.py), coloured by classes and cut to
a map's area as a small colour GeoTIFF the engine lays over the land (multiplied, so white is nothing).

Between grid points a value is interpolated from the four around it: the classes then follow smooth bands
rather than 5 km squares. The grid itself is no finer than 5 km: the map says so in its legend title.
"""
from __future__ import annotations

import bisect
import json
import math
from functools import lru_cache
from pathlib import Path

from . import relief, tm

VERSION = 1                                   # raise when the picture is made otherwise
MOST_PIXELS = 900_000
FINEST = 100.0                                # metres: a cell is never smaller, however small the area
SAMPLE_EVERY = 32                             # pixels between points projected exactly; those between are interpolated
WHITE = b"\xff\xff\xff"


def load(path: Path) -> dict:
    """{(lon, lat) rounded: [temperature, rain]} and the grid's step, from prep/climate.py's file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"step": data["step"], "period": data["period"],
            "cells": {(round(lon, 3), round(lat, 3)): (t, r) for lon, lat, t, r in data["cells"]}}


@lru_cache(maxsize=2)
def normals(path: Path) -> dict:
    return load(path)


def value_at(grid: dict, lon: float, lat: float, which: int) -> float | None:
    """The normal at a place, from the grid points around it weighted by nearness; None where none has one."""
    step = grid["step"]
    i, j = math.floor(lon / step), math.floor(lat / step)
    fx, fy = lon / step - i, lat / step - j
    total = weight = 0.0
    for di, dj, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        cell = grid["cells"].get((round((i + di) * step, 3), round((j + dj) * step, 3)))
        if cell is not None and cell[which] is not None and w > 0:
            total += cell[which] * w
            weight += w
    return total / weight if weight > 0 else None


def window(bounds: list) -> tuple:
    """(west, south, cell, width, height) in TM2 metres of the picture covering `bounds` (degrees)."""
    west, south = tm.from_lon_lat(bounds[0], bounds[1])
    east, north = tm.from_lon_lat(bounds[2], bounds[3])
    cell = max(FINEST, math.ceil(math.sqrt((east - west) * (north - south) / MOST_PIXELS)))
    return west, south, cell, max(1, math.ceil((east - west) / cell)), max(1, math.ceil((north - south) / cell))


def picture(grid: dict, which: int, breaks: list, colours: list, bounds: list, polygons: list) -> tuple:
    """The rows (from the north, RGB bytes) of the area classed and coloured, white outside the area or
    where the grid has nothing; and (west, north, cell) of the picture's north-west corner."""
    west, south, cell, width, height = window(bounds)
    filled = relief.inside(width, height, west + cell / 2, south + cell / 2, cell, polygons)
    paint = [bytes(int(c[n:n + 2], 16) for n in (1, 3, 5)) for c in colours]
    rows = []
    for row in range(height - 1, -1, -1):
        y = south + (row + 0.5) * cell
        anchors = [tm.to_lon_lat(west + (col + 0.5) * cell, y) for col in range(0, width + SAMPLE_EVERY, SAMPLE_EVERY)]
        line = bytearray(WHITE * width)
        inside = filled[row]
        for col in range(width):
            if not inside[col]:
                continue
            k, part = divmod(col, SAMPLE_EVERY)
            (lon_a, lat_a), (lon_b, lat_b) = anchors[k], anchors[min(k + 1, len(anchors) - 1)]
            share = part / SAMPLE_EVERY
            value = value_at(grid, lon_a + (lon_b - lon_a) * share, lat_a + (lat_b - lat_a) * share, which)
            if value is not None:
                line[3 * col:3 * col + 3] = paint[bisect.bisect_right(breaks, value)]
        rows.append(bytes(line))
    return rows, (west, south + height * cell, cell)


def write(rows: list, corner: tuple, path: Path) -> None:
    west, north, cell = corner
    width = len(rows[0]) // 3
    path.write_bytes(relief.tiff(width, rows, west, north, cell, samples=3, bits=8, signed=False, nodata=None))

