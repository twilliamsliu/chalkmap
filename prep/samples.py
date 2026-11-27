#!/usr/bin/env python3
"""Draws a fixed set of sample maps, and compares two such sets: for trying a new rustgis-cli before taking it.

    python3 prep/samples.py draw FOLDER [--engine PATH]       the samples, with this engine (default: the workspace's)
    python3 prep/samples.py compare FOLDER_A FOLDER_B         which differ, and by how many pixels; a picture of each difference

Draw the samples with the engine in use, then with the one to try (into another folder), then compare. A map that
differs gets FOLDER_B/diff-NAME.png: the new picture greyed, with the pixels that changed in red. Look at each one.
The samples are every template in colour and in grey, a zoomed map with every kind of name, and world maps in each
projection. Layers whose data set is not added are left out as in the editor: add them first for a full comparison.
Standard library only: the PNG files the engine writes (8-bit RGB or RGBA, not interlaced) are read here.
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geomaps import catalog, render, templates                 # noqa: E402

DPI = 100
MANIFEST = "samples.json"
ZOOMED_VIEW = {"center": [121.55, 25.05], "scale": 400000}         # the Taipei basin: counties, heights and rivers all named
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def samples(cat: catalog.Catalog, world_codes: list) -> dict:
    """{name: recipe changes}: the maps drawn every time, in the same order."""
    found = {}
    for template in templates.offered(cat, world_codes):
        for colour in ("colour", "grey"):
            found[f"{template['id']}-{colour}"] = {**template["recipe"], "colour": colour}
    taiwan = next(t["recipe"] for t in templates.offered(cat, world_codes) if t["id"] == "density")
    found["zoomed-names"] = {**taiwan, "view": ZOOMED_VIEW, "counties": {**taiwan["counties"], "labels": "name"},
                             "contours": {**taiwan["contours"], "show": True, "labels": True},
                             "rivers": {**taiwan["rivers"], "show": True, "names": ["淡水河", "基隆河"]}}
    if world_codes:
        world = next(t["recipe"] for t in templates.offered(cat, world_codes) if t["id"] == "world")
        for projection in catalog.PROJECTIONS:
            found[f"world-{projection}"] = {**world, "world": {**world["world"], "projection": projection}}
    return found


def draw(folder: Path, engine: Path | None = None) -> dict:
    """Draws every sample into `folder`, with `engine` in place of the workspace's. Gives and saves the manifest."""
    if engine:
        catalog.CLI = engine.resolve()
    cat = catalog.load()
    codes = catalog.load_world().codes if catalog.WORLD_FILE.exists() else []
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {"engine": str(catalog.CLI), "engine_sha256": sha256_of(catalog.CLI), "dpi": DPI, "maps": {}}
    for name, changes in samples(cat, codes).items():
        out = folder / f"{name}.png"
        try:
            result = render.render(changes, out, DPI, cat)
            manifest["maps"][name] = {"sha256": sha256_of(out), "missingPacks": result["meta"].get("missingPacks", [])}
        except Exception as error:                 # one failing sample is itself a finding: the rest are still drawn
            manifest["maps"][name] = {"error": f"{type(error).__name__}: {error}"}
        print(name, manifest["maps"][name].get("error") or "drawn", flush=True)
    (folder / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_png(path: Path) -> tuple:
    """(width, height, rows of RGBA bytes) of an 8-bit RGB or RGBA PNG that is not interlaced. Raises ValueError for others."""
    data = path.read_bytes()
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError(f"{path.name}: not a PNG")
    at, chunks, header = len(PNG_SIGNATURE), [], None
    while at < len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            chunks.append(body)
        at += 12 + length
    width, height, depth, colour, _, _, interlace = header
    if depth != 8 or colour not in (2, 6) or interlace:
        raise ValueError(f"{path.name}: depth {depth}, colour type {colour}, interlace {interlace}: not read here")
    channels = 4 if colour == 6 else 3
    raw, stride, rows, previous = zlib.decompress(b"".join(chunks)), width * channels, [], bytearray(width * channels)
    for row in range(height):
        start = row * (stride + 1)
        line = unfilter(raw[start], bytearray(raw[start + 1:start + 1 + stride]), previous, channels)
        rows.append(bytes(line) if channels == 4 else b"".join(bytes(line[i:i + 3]) + b"\xff" for i in range(0, stride, 3)))
        previous = line
    return width, height, rows


def unfilter(kind: int, line: bytearray, above: bytearray, step: int) -> bytearray:
    """Undoes one PNG row's filter (none, sub, up, average, Paeth), in place."""
    for i in range(len(line)):
        left = line[i - step] if i >= step else 0
        up, corner = above[i], above[i - step] if i >= step else 0
        if kind == 1:
            line[i] = (line[i] + left) & 0xFF
        elif kind == 2:
            line[i] = (line[i] + up) & 0xFF
        elif kind == 3:
            line[i] = (line[i] + (left + up) // 2) & 0xFF
        elif kind == 4:
            p = left + up - corner
            pa, pb, pc = abs(p - left), abs(p - up), abs(p - corner)
            line[i] = (line[i] + (left if pa <= pb and pa <= pc else up if pb <= pc else corner)) & 0xFF
    return line


def write_png(path: Path, width: int, height: int, rows: list) -> None:
    """An 8-bit RGBA PNG of `rows` (bytes, width * 4 each), unfiltered."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    pixels = zlib.compress(b"".join(b"\x00" + row for row in rows), 6)
    path.write_bytes(PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", pixels) + chunk(b"IEND", b""))


def difference(a: Path, b: Path, picture: Path | None = None) -> float:
    """The share of pixels that differ between two pictures of one size (1.0 if their sizes differ). With
    `picture`, writes `b` greyed and faint with the differing pixels in red."""
    (wa, ha, rows_a), (wb, hb, rows_b) = read_png(a), read_png(b)
    if (wa, ha) != (wb, hb):
        return 1.0
    changed, marked = 0, []
    for row_a, row_b in zip(rows_a, rows_b):
        line = bytearray()
        for i in range(0, len(row_b), 4):
            if row_a[i:i + 4] != row_b[i:i + 4]:
                changed += 1
                line += b"\xe0\x10\x10\xff"
            else:
                grey = 200 + (row_b[i] + row_b[i + 1] + row_b[i + 2]) // 3 * 55 // 255
                line += bytes((grey, grey, grey, 255))
        marked.append(bytes(line))
    if picture and changed:
        write_png(picture, wb, hb, marked)
    return changed / (wa * ha)


def compare(first: Path, second: Path) -> list:
    """[(name, what)] for every sample in either folder: same, differs (with the share of pixels), or missing."""
    known = [json.loads((f / MANIFEST).read_text(encoding="utf-8"))["maps"] for f in (first, second)]
    found = []
    for name in sorted(set(known[0]) | set(known[1])):
        a, b = known[0].get(name), known[1].get(name)
        if not a or not b or "error" in a or "error" in b:
            found.append((name, f"cannot compare: {(a or {}).get('error', 'missing') if not a or 'error' in a else b.get('error', 'missing')}"))
        elif a["sha256"] == b["sha256"]:
            found.append((name, "same"))
        else:
            share = difference(first / f"{name}.png", second / f"{name}.png", second / f"diff-{name}.png")
            found.append((name, f"differs: {share:.3%} of pixels" if share else "same pixels, different file"))
    return found


def main(arguments: list) -> int:
    if arguments[:1] == ["draw"] and len(arguments) in (2, 4) and (len(arguments) == 2 or arguments[2] == "--engine"):
        made = draw(Path(arguments[1]), Path(arguments[3]) if len(arguments) == 4 else None)
        return 1 if any("error" in entry for entry in made["maps"].values()) else 0
    if arguments[:1] == ["compare"] and len(arguments) == 3:
        found = compare(Path(arguments[1]), Path(arguments[2]))
        for name, what in found:
            print(f"{name}: {what}")
        return 0 if all(what == "same" for _, what in found) else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
