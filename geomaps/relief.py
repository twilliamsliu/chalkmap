"""Shaded relief: the heights of a map's area, thinned as for the contours, written as a small GeoTIFF the
engine shades and lays over the land. The teacher's 20 m elevation model is far too large for the engine to
read whole (about 190 million cells); the window cut here is at most `contours.MAX_CELLS`.
"""
from __future__ import annotations

import math
import struct
from array import array
from pathlib import Path

from . import contours, elevation

VERSION = 3                                   # raise when the window is made otherwise
MISSING = elevation.MISSING                   # sea and gaps, said to the engine as GDAL's no-data tag
TAG_NODATA, TAG_PIXEL_SCALE, TAG_TIEPOINT, TAG_GEOKEYS = 42113, 33550, 33922, 34735
ASCII, SHORT_TYPE, DOUBLE = 2, 3, 12
# GeoTIFF keys: version 1.1.0, 4 keys; a projected model, pixels as areas, EPSG:3826, metres.
GEOKEYS = (1, 1, 0, 4, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 3826, 3076, 0, 1, 9001)


def heights(grid: contours.Grid) -> list:
    """The grid's rows from the north, as whole metres, missing samples as MISSING."""
    rows = []
    for row in range(grid.height - 1, -1, -1):              # the grid runs south to north; a TIFF north to south
        base = row * grid.width
        rows.append(array("h", [MISSING if v <= contours.TIFF_NODATA_BELOW else max(-32000, min(32000, math.floor(v + 0.5)))
                                for v in grid.z[base:base + grid.width]]))
    return rows


def tiff(width: int, rows: list, west: float = 0.0, north: float = 0.0, cell: float = 1.0) -> bytes:
    """An uncompressed 16-bit GeoTIFF of these rows, one strip each: in TWD97 TM2 (EPSG:3826) with its
    north-west corner at (`west`, `north`) and square cells of `cell` metres, and GDAL's no-data tag."""
    height, row_bytes = len(rows), 2 * width
    extra = [  # tag, type, count, packed values: each written after the pixels, its entry pointing at it
        (TAG_NODATA, ASCII, len(f"{MISSING}") + 1, f"{MISSING}\x00".encode("ascii")),
        (TAG_PIXEL_SCALE, DOUBLE, 3, struct.pack("<3d", cell, cell, 0.0)),
        (TAG_TIEPOINT, DOUBLE, 6, struct.pack("<6d", 0.0, 0.0, 0.0, west, north, 0.0)),
        (TAG_GEOKEYS, SHORT_TYPE, len(GEOKEYS), struct.pack(f"<{len(GEOKEYS)}H", *GEOKEYS)),
    ]
    pixels_at = 8
    at = pixels_at + row_bytes * height
    offsets_at, at = at, at + 4 * height
    sizes_at, at = at, at + 4 * height
    blocks, placed = [], []
    for tag, kind, count, data in extra:
        placed.append((tag, kind, count, at))
        padded = data + b"\x00" * (len(data) % 2)
        blocks.append(padded)
        at += len(padded)
    tags = [(elevation.TAG_WIDTH, elevation.LONG, 1, width), (elevation.TAG_HEIGHT, elevation.LONG, 1, height),
            (elevation.TAG_BITS, elevation.SHORT, 1, 16), (elevation.TAG_COMPRESSION, elevation.SHORT, 1, 1),
            (elevation.TAG_PHOTOMETRIC, elevation.SHORT, 1, 1),
            (elevation.TAG_STRIP_OFFSETS, elevation.LONG, height, offsets_at if height > 1 else pixels_at),
            (elevation.TAG_SAMPLES, elevation.SHORT, 1, 1), (elevation.TAG_ROWS_PER_STRIP, elevation.LONG, 1, 1),
            (elevation.TAG_STRIP_BYTES, elevation.LONG, height, sizes_at if height > 1 else row_bytes),
            (elevation.TAG_SAMPLE_FORMAT, elevation.SHORT, 1, elevation.SIGNED_SAMPLES), *placed]
    tags.sort()
    head = b"II*\x00" + struct.pack("<I", at)
    pixels = b"".join(row.tobytes() for row in rows)
    offsets = struct.pack(f"<{height}I", *(pixels_at + row_bytes * n for n in range(height)))
    sizes = struct.pack(f"<{height}I", *([row_bytes] * height))
    entries = b"".join(struct.pack("<HHII", *tag) for tag in tags)
    return head + pixels + offsets + sizes + b"".join(blocks) + struct.pack("<H", len(tags)) + entries + b"\x00" * 4


def mask(grid: contours.Grid, polygons: list) -> None:
    """Marks missing every cell whose centre lies outside the polygons (each a list of rings in TM2 metres,
    the first its outline and the rest its holes), so the shading stops at the area's edge. Each polygon is
    filled row by row between the edges that cross it, apart from the others: a county inside another (新竹市
    in the hole of 新竹縣) is inside, not cancelled out."""
    crossings: list = [{} for _ in range(grid.height)]
    for index, polygon in enumerate(polygons):
        for ring in polygon:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                if y1 == y2:
                    continue
                low, high = (y1, y2) if y1 < y2 else (y2, y1)
                first = max(0, math.ceil((low - grid.y0) / grid.cell))
                last = min(grid.height - 1, math.ceil((high - grid.y0) / grid.cell) - 1)
                for row in range(first, last + 1):
                    y = grid.y0 + row * grid.cell
                    crossings[row].setdefault(index, []).append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    for row, by_polygon in enumerate(crossings):
        inside = array("b", [0]) * grid.width
        for xs in by_polygon.values():
            xs.sort()
            for start, end in zip(xs[::2], xs[1::2]):
                low = max(0, math.ceil((start - grid.x0) / grid.cell))
                high = min(grid.width - 1, math.floor((end - grid.x0) / grid.cell))
                for col in range(low, high + 1):
                    inside[col] = 1
        base = row * grid.width
        for col in range(grid.width):
            if not inside[col]:
                grid.z[base + col] = contours.NODATA


def write(grid: contours.Grid, path: Path) -> None:
    """The grid as `path` (.tif). Its place is in its own tags: given a .tfw beside it instead, the engine puts
    a window that does not fill the view kilometres off."""
    north = grid.y0 + (grid.height - 0.5) * grid.cell      # the north-west corner: half a cell beyond the centre
    path.write_bytes(tiff(grid.width, heights(grid), grid.x0 - grid.cell / 2, north, grid.cell))
