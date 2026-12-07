"""Contour lines traced from the Ministry of the Interior's 20 m elevation GeoTIFF.

The engine has no contour command and Taiwan publishes no contour vector data, so the lines are
traced here with marching squares, standard library only. A county at full resolution takes a few
seconds; results are cached by the caller.
"""
from __future__ import annotations

import math
import struct
from array import array
from dataclasses import dataclass
from pathlib import Path

from . import tm

NODATA = -9999.0
TIFF_NODATA_BELOW = -999                      # the file marks sea and gaps with a large negative height
TAG_WIDTH, TAG_HEIGHT, TAG_BITS, TAG_COMPRESSION, TAG_STRIP_OFFSETS, TAG_ROWS_PER_STRIP = 256, 257, 258, 259, 273, 278
REGULAR, INDEX, SUPPLEMENTARY = 0, 1, 2       # a line's KIND
MIN_VERTICES = 4                              # shorter lines are specks at any scale drawn here
CHECK_EVERY_ROWS = 256                        # how often reading a window looks whether the drawing was called off
MAX_CELLS = 2_500_000                         # grid cells traced at once; larger areas are thinned
INTERVALS = [10, 20, 50, 100, 250, 500]
INDEX_EVERY = {10: 50, 20: 100, 50: 250, 100: 500, 250: 1000, 500: 1000}
EDGE_KEYS = {"S": lambda c, r: (c, r, 0), "N": lambda c, r: (c, r + 1, 0),
             "W": lambda c, r: (c, r, 1), "E": lambda c, r: (c + 1, r, 1)}
CASES = {1: ("S", "W"), 2: ("S", "E"), 3: ("E", "W"), 4: ("E", "N"), 6: ("S", "N"), 7: ("N", "W"),
         8: ("N", "W"), 9: ("S", "N"), 11: ("E", "N"), 12: ("E", "W"), 13: ("S", "E"), 14: ("S", "W")}


class ElevationError(Exception):
    """The elevation file is missing or not in the layout this reader handles."""


@dataclass(frozen=True)
class Grid:
    """Heights on a square grid, row 0 at the south; `x0`, `y0` are the south-west point in metres."""
    width: int
    height: int
    cell: float
    x0: float
    y0: float
    z: array

    def xy(self, col: float, row: float) -> tuple:
        return self.x0 + col * self.cell, self.y0 + row * self.cell


def step_for(bounds: list, pixel: float = 20.0) -> int:
    """How far to thin the grid so an area (degrees) traces within MAX_CELLS."""
    west, south = tm.from_lon_lat(bounds[0], bounds[1])
    east, north = tm.from_lon_lat(bounds[2], bounds[3])
    cells = max(east - west, pixel) * max(north - south, pixel) / pixel ** 2
    return max(1, math.ceil(math.sqrt(cells / MAX_CELLS)))


def smallest_interval(step: int, pixel: float = 20.0) -> int:
    """The finest interval worth drawing from a grid thinned by `step`: about a tenth of its spacing."""
    spacing = step * pixel
    return next((i for i in INTERVALS if i >= spacing / 10 * 5), INTERVALS[-1])


DAMAGED = "高程資料讀不出來，可能損壞了；請到「圖資管理」重新安裝地形的圖資"


def read_window(path: Path, bounds: list, step: int) -> Grid:
    """Every `step`th sample inside `bounds` (degrees) of an uncompressed, one-row-per-strip, 16-bit GeoTIFF.
    A file or world file that cannot be read as one is an ElevationError, like a missing one."""
    world_file = path.with_suffix(".tfw")
    if not path.exists() or not world_file.exists():
        raise ElevationError(f"elevation file not found: {path}")
    try:
        return _read_window(path, world_file, bounds, step)
    except (struct.error, KeyError, IndexError, ValueError) as error:
        raise ElevationError(f"{DAMAGED}（{path.name}：{type(error).__name__}）") from error


def _read_window(path: Path, world_file: Path, bounds: list, step: int) -> Grid:
    world = [float(v) for v in world_file.read_text().split()]
    pixel, west, north = world[0], world[4], world[5]           # the centre of the north-west pixel
    x_min, y_min = tm.from_lon_lat(bounds[0], bounds[1])
    x_max, y_max = tm.from_lon_lat(bounds[2], bounds[3])
    with open(path, "rb") as f:
        if f.read(4) != b"II*\x00":
            raise ElevationError(f"{path.name}: not a little-endian TIFF")
        f.seek(struct.unpack("<I", f.read(4))[0])
        entries = struct.unpack("<H", f.read(2))[0]
        tags = {tag: value for tag, _, _, value in struct.iter_unpack("<HHII", f.read(12 * entries))}
        if (tags[TAG_BITS], tags[TAG_COMPRESSION], tags[TAG_ROWS_PER_STRIP]) != (16, 1, 1):
            raise ElevationError(f"{path.name}: expected uncompressed 16-bit rows, one per strip")
        full_width, full_height = tags[TAG_WIDTH], tags[TAG_HEIGHT]
        col_lo = max(0, int((x_min - west) // pixel))
        col_hi = min(full_width - 1, int((x_max - west) // pixel) + 1)
        row_lo = max(0, int((north - y_max) // pixel))
        row_hi = min(full_height - 1, int((north - y_min) // pixel) + 1)
        if col_lo >= col_hi or row_lo >= row_hi:
            raise ElevationError("the area lies outside the elevation data")
        f.seek(tags[TAG_STRIP_OFFSETS])
        offsets = struct.unpack(f"<{full_height}I", f.read(4 * full_height))
        rows, cols = range(row_lo, row_hi + 1, step), range(col_lo, col_hi + 1, step)
        width, height = len(cols), len(rows)
        z = array("f", [NODATA]) * (width * height)
        from . import engine                                    # here: engine imports what imports this module
        for index, row in enumerate(rows):                      # the file runs north to south
            if index % CHECK_EVERY_ROWS == 0:
                engine.checkpoint()                             # a large window takes seconds: called off, stopped
            f.seek(offsets[row] + 2 * col_lo)
            samples = array("h")
            samples.frombytes(f.read(2 * (col_hi - col_lo + 1)))
            base = (height - 1 - index) * width
            for col, value in enumerate(samples[::step]):
                if value > TIFF_NODATA_BELOW:
                    z[base + col] = value
    return Grid(width, height, pixel * step, west + col_lo * pixel, north - rows[-1] * pixel, z)


def cell_segments(z00: float, z10: float, z11: float, z01: float, level: float) -> list:
    """The edges a contour at `level` joins in one cell, as pairs from S, E, N, W.

    Corners are south-west, south-east, north-east, north-west. A saddle is split by the cell's mean.
    """
    case = (z00 >= level) | (z10 >= level) << 1 | (z11 >= level) << 2 | (z01 >= level) << 3
    if case in (0, 15):
        return []
    if case in (5, 10):
        high_centre = (z00 + z10 + z11 + z01) / 4 >= level
        return [("S", "E"), ("N", "W")] if (case == 5) == high_centre else [("S", "W"), ("N", "E")]
    return [CASES[case]]


def trace(grid: Grid, interval: float, extra: list) -> dict:
    """Per level, the contour's pieces as pairs of edge keys. An edge key names one grid edge, so
    pieces from neighbouring cells meet on identical keys and need no coordinate matching."""
    w, z = grid.width, grid.z
    levels: dict = {}

    def add(level: float, corners: tuple, c: int, r: int) -> None:
        for a, b in cell_segments(*corners, level):
            levels.setdefault(level, []).append((EDGE_KEYS[a](c, r), EDGE_KEYS[b](c, r)))

    for r in range(grid.height - 1):
        base, above = r * w, (r + 1) * w
        for c in range(w - 1):
            z00, z10, z01, z11 = z[base + c], z[base + c + 1], z[above + c], z[above + c + 1]
            if z00 == NODATA or z10 == NODATA or z01 == NODATA or z11 == NODATA:
                continue
            low, high = min(z00, z10, z01, z11), max(z00, z10, z01, z11)
            k = max(math.floor(low / interval) + 1, 1)          # from the first level above sea level
            while k * interval <= high:
                add(k * interval, (z00, z10, z11, z01), c, r)
                k += 1
            for level in extra:                                 # for flat ground below the first contour
                if low < level <= high:
                    add(level, (z00, z10, z11, z01), c, r)
    return levels


def crossing(grid: Grid, key: tuple, level: float) -> tuple:
    """Where a contour at `level` crosses a grid edge, in grid units."""
    c, r, vertical = key
    start = grid.z[r * grid.width + c]
    end = grid.z[(r + 1) * grid.width + c] if vertical else grid.z[r * grid.width + c + 1]
    t = 0.5 if end == start else (level - start) / (end - start)
    return (c, r + t) if vertical else (c + t, r)


def stitch(pieces: list) -> list:
    """Chains of edge keys from pieces that share an edge. Each edge carries at most two pieces."""
    at: dict = {}
    for index, (a, b) in enumerate(pieces):
        at.setdefault(a, []).append(index)
        at.setdefault(b, []).append(index)
    used = [False] * len(pieces)

    def walk(piece: int, key: tuple) -> list:
        chain = [key]
        while True:
            used[piece] = True
            a, b = pieces[piece]
            key = b if a == key else a
            chain.append(key)
            following = [p for p in at[key] if not used[p]]
            if not following:
                return chain
            piece = following[0]

    lines = [walk(owners[0], key) for key, owners in at.items() if len(owners) == 1 and not used[owners[0]]]
    lines += [walk(index, pieces[index][0]) for index in range(len(pieces)) if not used[index]]   # closed rings
    return lines


def features(grid: Grid, interval: int, extra: list) -> list:
    """GeoJSON LineStrings with ELEV, KIND and LABEL (the height; empty on regular contours)."""
    index_every = INDEX_EVERY.get(interval, interval * 5)
    out = []
    for level, pieces in sorted(trace(grid, interval, extra).items()):
        kind = SUPPLEMENTARY if level in extra else INDEX if level % index_every == 0 else REGULAR
        for chain in stitch(pieces):
            if len(chain) < MIN_VERTICES:
                continue
            coords = [tm.to_lon_lat(*grid.xy(*crossing(grid, key, level))) for key in chain]
            out.append({"type": "Feature",
                        "properties": {"ELEV": int(level), "KIND": kind, "LABEL": "" if kind == REGULAR else str(int(level))},
                        "geometry": {"type": "LineString", "coordinates": coords}})
    return out


def contours(path: Path, bounds: list, interval: int, extra: list) -> dict:
    """A GeoJSON FeatureCollection of contours inside `bounds` (west, south, east, north in degrees)."""
    grid = read_window(path, bounds, step_for(bounds))
    extra = [level for level in extra if level % interval and level < interval]
    return {"type": "FeatureCollection", "features": features(grid, interval, extra)}
