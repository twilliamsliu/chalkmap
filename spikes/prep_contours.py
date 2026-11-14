#!/usr/bin/env python3
"""Trace contour lines from the Ministry of the Interior's 20 m DTM and write them as GeoJSON.

Spike for the feasibility check. rustgis-cli 0.6.0 has no contour command and Taiwan publishes no
contour vector data, so the lines are traced here with marching squares. Standard library only, so
nothing has to be installed; it is slow (minutes for the whole island) and that is accepted.

Input, both in TWD97 TM2 zone 121 (EPSG:3826) on a 20 m grid: the per-county .grd files, plain text
rows of "easting northing height"; or the whole-island GeoTIFF (uncompressed 16-bit strips) with
its .tfw world file. Output: LineStrings in longitude and latitude with the properties
ELEV (metres), INDEX (0 regular, 1 index, 2 supplementary) and LABEL (the height; empty on regular ones).

  prep_contours.py OUT.geojson --interval 50 --index 250 [--step 1] GRD [GRD ...]
  prep_contours.py OUT.geojson --interval 500 --index 1000 --step 10 --tif dem_20m.tif
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from array import array
from pathlib import Path

GRID = 20                                     # metres between the DTM's points
NODATA = -9999.0
TIFF_NODATA_BELOW = -999                      # the GeoTIFF marks sea and gaps with a large negative height
TAG_WIDTH, TAG_HEIGHT, TAG_BITS, TAG_COMPRESSION, TAG_STRIP_OFFSETS, TAG_ROWS_PER_STRIP = 256, 257, 258, 259, 273, 278
SUPPLEMENTARY = 2                             # INDEX of a supplementary contour (0 regular, 1 index)
MIN_VERTICES = 4                              # shorter lines are specks at any scale drawn here

# TWD97 TM2 zone 121: GRS 80, central meridian 121°E, scale 0.9999, false easting 250 km.
A, F = 6378137.0, 1 / 298.257222101
K0, LON0, FALSE_EASTING = 0.9999, math.radians(121.0), 250000.0
E2 = F * (2 - F)
E1 = (1 - math.sqrt(1 - E2)) / (1 + math.sqrt(1 - E2))
EP2 = E2 / (1 - E2)


def to_lon_lat(x: float, y: float) -> list:
    """Inverse transverse Mercator (Snyder 1987, eq. 8-17 to 8-25)."""
    m = y / K0
    mu = m / (A * (1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256))
    phi1 = (mu + (3 * E1 / 2 - 27 * E1 ** 3 / 32) * math.sin(2 * mu)
            + (21 * E1 ** 2 / 16 - 55 * E1 ** 4 / 32) * math.sin(4 * mu)
            + (151 * E1 ** 3 / 96) * math.sin(6 * mu) + (1097 * E1 ** 4 / 512) * math.sin(8 * mu))
    sin1, cos1, tan1 = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    c1, t1 = EP2 * cos1 ** 2, tan1 ** 2
    n1 = A / math.sqrt(1 - E2 * sin1 ** 2)
    r1 = A * (1 - E2) / (1 - E2 * sin1 ** 2) ** 1.5
    d = (x - FALSE_EASTING) / (n1 * K0)
    lat = phi1 - (n1 * tan1 / r1) * (
        d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * EP2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * EP2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = LON0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6
                  + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * EP2 + 24 * t1 ** 2) * d ** 5 / 120) / cos1
    return [round(math.degrees(lon), 6), round(math.degrees(lat), 6)]


def read_points(paths: list, step: int) -> dict:
    """Heights keyed by (column, row) on a grid `step` DTM points wide; later files win on overlaps."""
    cell = GRID * step
    points: dict = {}
    for path in paths:
        with open(path, encoding="ascii", errors="replace") as f:
            for line in f:
                parts = line.split()
                if len(parts) != 3:
                    continue
                x, y = int(float(parts[0])), int(float(parts[1]))
                if x % cell or y % cell:
                    continue
                points[(x // cell, y // cell)] = float(parts[2])
    return points


class Grid:
    """A dense grid of heights, row 0 at the south. `x0`, `y0` are the south-west point in metres."""

    def __init__(self, width: int, height: int, cell: int, x0: float, y0: float, z: array):
        self.width, self.height, self.cell, self.x0, self.y0, self.z = width, height, cell, x0, y0, z

    @classmethod
    def from_points(cls, points: dict, cell: int) -> "Grid":
        cols = [c for c, _ in points]
        rows = [r for _, r in points]
        col0, row0 = min(cols), min(rows)
        width, height = max(cols) - col0 + 1, max(rows) - row0 + 1
        z = array("f", [NODATA]) * (width * height)
        for (c, r), value in points.items():
            z[(r - row0) * width + (c - col0)] = value
        return cls(width, height, cell, col0 * cell, row0 * cell, z)

    @classmethod
    def from_tif(cls, path: Path, step: int) -> "Grid":
        """Every `step`th sample of every `step`th row of an uncompressed, one-row-per-strip, 16-bit GeoTIFF."""
        world = [float(v) for v in path.with_suffix(".tfw").read_text().split()]
        pixel, west, north = world[0], world[4], world[5]       # the centre of the north-west pixel
        with open(path, "rb") as f:
            if f.read(4) != b"II*\x00":
                sys.exit(f"{path.name}: not a little-endian TIFF")
            f.seek(struct.unpack("<I", f.read(4))[0])
            entries = struct.unpack("<H", f.read(2))[0]
            tags = {tag: value for tag, _, _, value in struct.iter_unpack("<HHII", f.read(12 * entries))}
            if (tags[TAG_BITS], tags[TAG_COMPRESSION], tags[TAG_ROWS_PER_STRIP]) != (16, 1, 1):
                sys.exit(f"{path.name}: expected uncompressed 16-bit rows, one per strip")
            full_width, full_height = tags[TAG_WIDTH], tags[TAG_HEIGHT]
            f.seek(tags[TAG_STRIP_OFFSETS])
            offsets = struct.unpack(f"<{full_height}I", f.read(4 * full_height))
            rows = range(0, full_height, step)
            width, height = len(range(0, full_width, step)), len(rows)
            z = array("f", [NODATA]) * (width * height)
            for index, row in enumerate(rows):                  # the file runs north to south
                f.seek(offsets[row])
                samples = array("h")
                samples.frombytes(f.read(2 * full_width))
                base = (height - 1 - index) * width
                for col, value in enumerate(samples[::step]):
                    if value > TIFF_NODATA_BELOW:
                        z[base + col] = value
        south = north - (rows[-1]) * pixel
        return cls(width, height, int(pixel) * step, west, south, z)

    def xy(self, col: float, row: float) -> tuple:
        return self.x0 + col * self.cell, self.y0 + row * self.cell


def cell_segments(z00: float, z10: float, z11: float, z01: float, level: float) -> list:
    """The edges a contour at `level` joins in one cell: pairs from S, E, N, W.

    Corners are south-west, south-east, north-east, north-west. A saddle is split by the cell's mean.
    """
    case = (z00 >= level) | (z10 >= level) << 1 | (z11 >= level) << 2 | (z01 >= level) << 3
    if case in (0, 15):
        return []
    if case in (5, 10):
        high_centre = (z00 + z10 + z11 + z01) / 4 >= level
        if (case == 5) == high_centre:
            return [("S", "E"), ("N", "W")]
        return [("S", "W"), ("N", "E")]
    return [{1: ("S", "W"), 2: ("S", "E"), 3: ("E", "W"), 4: ("E", "N"), 6: ("S", "N"), 7: ("N", "W"),
             8: ("N", "W"), 9: ("S", "N"), 11: ("E", "N"), 12: ("E", "W"), 13: ("S", "E"), 14: ("S", "W")}[case]]


def trace(grid: Grid, interval: float, extra: list) -> dict:
    """Per level, the contour's pieces as pairs of edge keys. An edge key names one grid edge, so
    pieces from neighbouring cells meet on identical keys and need no coordinate matching."""
    w, z = grid.width, grid.z
    edge_key = {"S": lambda c, r: (c, r, 0), "N": lambda c, r: (c, r + 1, 0),
                "W": lambda c, r: (c, r, 1), "E": lambda c, r: (c + 1, r, 1)}
    levels: dict = {}
    for r in range(grid.height - 1):
        base, above = r * w, (r + 1) * w
        for c in range(w - 1):
            z00, z10, z01, z11 = z[base + c], z[base + c + 1], z[above + c], z[above + c + 1]
            if z00 == NODATA or z10 == NODATA or z01 == NODATA or z11 == NODATA:
                continue
            low, high = min(z00, z10, z01, z11), max(z00, z10, z01, z11)
            k = max(math.floor(low / interval) + 1, 1)      # from the first level above sea level
            while k * interval <= high:
                level = k * interval
                for a, b in cell_segments(z00, z10, z11, z01, level):
                    levels.setdefault(level, []).append((edge_key[a](c, r), edge_key[b](c, r)))
                k += 1
            for level in extra:                 # supplementary levels, for flat ground between regular ones
                if low < level <= high:
                    for a, b in cell_segments(z00, z10, z11, z01, level):
                        levels.setdefault(level, []).append((edge_key[a](c, r), edge_key[b](c, r)))
    return levels


def crossing(grid: Grid, key: tuple, level: float) -> tuple:
    """Where a contour at `level` crosses a grid edge, in grid units."""
    c, r, vertical = key
    w, z = grid.width, grid.z
    start = z[r * w + c]
    end = z[(r + 1) * w + c] if vertical else z[r * w + c + 1]
    t = 0.5 if end == start else (level - start) / (end - start)
    return (c, r + t) if vertical else (c + t, r)


def stitch(pieces: list) -> list:
    """Chains of edge keys from pieces that share an edge. Each edge carries at most two pieces."""
    at: dict = {}
    for index, (a, b) in enumerate(pieces):
        at.setdefault(a, []).append(index)
        at.setdefault(b, []).append(index)
    used = [False] * len(pieces)

    def walk(start_piece: int, start_key: tuple) -> list:
        chain, piece, key = [start_key], start_piece, start_key
        while True:
            used[piece] = True
            a, b = pieces[piece]
            key = b if a == key else a
            chain.append(key)
            following = [p for p in at[key] if not used[p]]
            if not following:
                return chain
            piece = following[0]

    lines = []
    ends = [key for key, owners in at.items() if len(owners) == 1]
    for key in ends:                           # open lines first, from an end
        if not used[at[key][0]]:
            lines.append(walk(at[key][0], key))
    for index in range(len(pieces)):           # what is left are closed rings
        if not used[index]:
            lines.append(walk(index, pieces[index][0]))
    return lines


def features(grid: Grid, levels: dict, index_every: float, extra: list) -> list:
    out = []
    for level in sorted(levels):
        for chain in stitch(levels[level]):
            if len(chain) < MIN_VERTICES:
                continue
            coords = [to_lon_lat(*grid.xy(*crossing(grid, key, level))) for key in chain]
            kind = SUPPLEMENTARY if level in extra else int(level % index_every == 0)
            out.append({"type": "Feature",
                        "properties": {"ELEV": int(level), "INDEX": kind,
                                       "LABEL": "" if kind == 0 else str(int(level))},
                        "geometry": {"type": "LineString", "coordinates": coords}})
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("grd", nargs="*")
    p.add_argument("--tif", type=Path, help="the whole-island GeoTIFF, in place of .grd files")
    p.add_argument("--interval", type=float, required=True, help="metres between contours")
    p.add_argument("--index", type=float, required=True, help="metres between index contours")
    p.add_argument("--extra", type=float, nargs="*", default=[],
                   help="supplementary levels below the first regular contour, e.g. 10 20 for a basin")
    p.add_argument("--step", type=int, default=1, help="use every Nth DTM point (1 = the full 20 m grid)")
    args = p.parse_args()

    if args.tif:
        grid = Grid.from_tif(args.tif, args.step)
    else:
        points = read_points(args.grd, args.step)
        if not points:
            sys.exit("no points read")
        grid = Grid.from_points(points, GRID * args.step)
    extra = [level for level in args.extra if level % args.interval]
    result = features(grid, trace(grid, args.interval, extra), args.index, extra)
    Path(args.out).write_text(json.dumps({"type": "FeatureCollection", "features": result}), encoding="utf-8")
    heights = [v for v in grid.z if v != NODATA]
    print(f"{len(heights)} points, grid {grid.width}x{grid.height} at {grid.cell} m, "
          f"heights {min(heights):.0f} to {max(heights):.0f} m, {len(result)} lines, "
          f"{sum(len(f['geometry']['coordinates']) for f in result)} vertices")


if __name__ == "__main__":
    main()
