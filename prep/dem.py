#!/usr/bin/env python3
"""Prepares the Ministry of the Interior's 20 m elevation model for the contour tracer.

    python3 prep/dem.py SOURCE.tif OUT/dem_20m.tif

The ministry's whole-island file (2026 edition: 32-bit float heights, sea and gaps marked missing)
is rewritten with heights rounded to whole metres as 16-bit integers, which halves the file and is
the layout `geomaps.contours` reads. Nothing else changes: same grid, same world file. The source's
SHA-256 is printed so the published file can be traced back to the download it came from.
"""
from __future__ import annotations

import hashlib
import math
import struct
import sys
from array import array
from dataclasses import dataclass
from pathlib import Path

TAG_WIDTH, TAG_HEIGHT, TAG_BITS, TAG_COMPRESSION, TAG_PHOTOMETRIC = 256, 257, 258, 259, 262
TAG_STRIP_OFFSETS, TAG_SAMPLES, TAG_ROWS_PER_STRIP, TAG_STRIP_BYTES, TAG_SAMPLE_FORMAT = 273, 277, 278, 279, 339
SHORT, LONG = 3, 4                            # TIFF field types
FLOAT_SAMPLES, SIGNED_SAMPLES = 3, 2          # TIFF SampleFormat values
MISSING = -32767                              # what the ministry's files use, and what is written
MISSING_BELOW = -999.0                        # any height under this is a missing sample, not a depth
LOWEST, HIGHEST = -32766, 32767
HEADER_BYTES, HASH_BLOCK = 8, 1 << 20


class SourceError(Exception):
    """The source file is missing or not in the layout this script converts."""


@dataclass(frozen=True)
class Report:
    width: int
    height: int
    missing: int
    lowest: int
    highest: int
    source_sha256: str


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(HASH_BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


def source_layout(f, name: str) -> tuple:
    """(width, height, strip offsets) of an uncompressed, one-row-per-strip, 32-bit float TIFF."""
    if f.read(4) != b"II*\x00":
        raise SourceError(f"{name}: not a little-endian TIFF")
    f.seek(struct.unpack("<I", f.read(4))[0])
    entries = struct.unpack("<H", f.read(2))[0]
    tags = {tag: value for tag, _, _, value in struct.iter_unpack("<HHII", f.read(12 * entries))}
    layout = (tags.get(TAG_BITS), tags.get(TAG_SAMPLE_FORMAT), tags.get(TAG_COMPRESSION), tags.get(TAG_ROWS_PER_STRIP))
    if layout != (32, FLOAT_SAMPLES, 1, 1):
        raise SourceError(f"{name}: expected uncompressed 32-bit float rows, one per strip; found "
                          f"bits={layout[0]} format={layout[1]} compression={layout[2]} rows/strip={layout[3]}")
    width, height = tags[TAG_WIDTH], tags[TAG_HEIGHT]
    if height < 2:
        raise SourceError(f"{name}: a single-row file is not an elevation model")
    f.seek(tags[TAG_STRIP_OFFSETS])
    return width, height, struct.unpack(f"<{height}I", f.read(4 * height))


def whole_metres(row: array) -> array:
    """One row of float heights as 16-bit integers, halves rounded up; missing and NaN become MISSING."""
    return array("h", [MISSING if not value > MISSING_BELOW                   # NaN fails every comparison
                       else min(HIGHEST, max(LOWEST, math.floor(value + 0.5))) for value in row])


def directory(width: int, height: int) -> bytes:
    """The TIFF tables that follow the samples: strip offsets, strip sizes, then the tag directory."""
    row_bytes = 2 * width
    offsets_at = HEADER_BYTES + row_bytes * height
    sizes_at = offsets_at + 4 * height
    tags = [(TAG_WIDTH, LONG, 1, width), (TAG_HEIGHT, LONG, 1, height), (TAG_BITS, SHORT, 1, 16),
            (TAG_COMPRESSION, SHORT, 1, 1), (TAG_PHOTOMETRIC, SHORT, 1, 1), (TAG_STRIP_OFFSETS, LONG, height, offsets_at),
            (TAG_SAMPLES, SHORT, 1, 1), (TAG_ROWS_PER_STRIP, LONG, 1, 1), (TAG_STRIP_BYTES, LONG, height, sizes_at),
            (TAG_SAMPLE_FORMAT, SHORT, 1, SIGNED_SAMPLES)]
    offsets = struct.pack(f"<{height}I", *(HEADER_BYTES + row_bytes * row for row in range(height)))
    sizes = struct.pack(f"<{height}I", *([row_bytes] * height))
    entries = b"".join(struct.pack("<HHII", *tag) for tag in tags)
    return offsets + sizes + struct.pack("<H", len(tags)) + entries + b"\x00" * 4


def convert(source: Path, target: Path) -> Report:
    """Writes `target` (and its world file) from `source`; a failed run leaves no target behind."""
    world_file = source.with_suffix(".tfw")
    if not source.exists() or not world_file.exists():
        raise SourceError(f"elevation file or its .tfw not found: {source}")
    with open(source, "rb") as f:
        width, height, offsets = source_layout(f, source.name)
        if HEADER_BYTES + 2 * width * height + 8 * height >= 1 << 32:
            raise SourceError(f"{source.name}: too large for a classic TIFF")
        target.parent.mkdir(parents=True, exist_ok=True)
        draft = target.with_name(target.name + ".part")
        missing, lowest, highest = 0, HIGHEST, LOWEST
        try:
            with open(draft, "wb") as out:
                out.write(b"II*\x00" + struct.pack("<I", HEADER_BYTES + 2 * width * height + 8 * height))
                for offset in offsets:
                    f.seek(offset)
                    row = array("f")
                    row.frombytes(f.read(4 * width))
                    if len(row) != width:
                        raise SourceError(f"{source.name}: the file ends before its last row")
                    heights = whole_metres(row)
                    present = [value for value in heights if value != MISSING]
                    missing += width - len(present)
                    if present:
                        lowest, highest = min(lowest, min(present)), max(highest, max(present))
                    out.write(heights.tobytes())
                out.write(directory(width, height))
            draft.replace(target)
        finally:
            draft.unlink(missing_ok=True)
    target.with_suffix(".tfw").write_text(world_file.read_text())
    return Report(width, height, missing, lowest, highest, sha256_of(source))


def main(arguments: list) -> int:
    if len(arguments) != 2:
        sys.stderr.write(__doc__)
        return 2
    try:
        report = convert(Path(arguments[0]), Path(arguments[1]))
    except SourceError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    total = report.width * report.height
    sys.stdout.write(f"{arguments[1]}: {report.width} x {report.height}, heights {report.lowest} to {report.highest} m, "
                     f"{report.missing / total:.1%} missing\nsource sha256 {report.source_sha256}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
