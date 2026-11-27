"""prep/samples.py: reading and writing the engine's PNG files, and telling two sets of samples apart."""
from __future__ import annotations

import importlib.util
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "prep" / "samples.py"
spec = importlib.util.spec_from_file_location("samples", HERE)
samples = importlib.util.module_from_spec(spec)
spec.loader.exec_module(samples)

RED, WHITE = b"\xff\x00\x00\xff", b"\xff\xff\xff\xff"


def filtered_png(path: Path, rows: list, kinds: list) -> None:
    """An RGBA PNG whose rows are stored with the PNG filters given (0 none, 1 sub, 2 up), as encoders do."""
    out, above = b"", bytes(len(rows[0]))
    for row, kind in zip(rows, kinds):
        if kind == 1:
            stored = bytes((row[i] - (row[i - 4] if i >= 4 else 0)) & 0xFF for i in range(len(row)))
        elif kind == 2:
            stored = bytes((row[i] - above[i]) & 0xFF for i in range(len(row)))
        else:
            stored = row
        out += bytes([kind]) + stored
        above = row
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    path.write_bytes(samples.PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", len(rows[0]) // 4, len(rows), 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(out)) + chunk(b"IEND", b""))


class PngTest(unittest.TestCase):
    def setUp(self) -> None:
        self.here = Path(tempfile.mkdtemp())

    def test_what_is_written_is_read_back(self):
        rows = [RED + WHITE, WHITE + RED]
        samples.write_png(self.here / "a.png", 2, 2, rows)
        self.assertEqual(samples.read_png(self.here / "a.png"), (2, 2, rows))

    def test_rows_stored_with_filters_are_read_as_they_are(self):
        rows = [bytes(range(i, i + 12)) for i in (0, 40, 80)]
        filtered_png(self.here / "f.png", rows, [0, 1, 2])
        self.assertEqual(samples.read_png(self.here / "f.png")[2], rows)

    def test_a_file_that_is_no_png_is_refused(self):
        (self.here / "x.png").write_bytes(b"not a picture")
        with self.assertRaises(ValueError):
            samples.read_png(self.here / "x.png")

    def test_the_share_of_pixels_that_differ_and_a_picture_of_them(self):
        samples.write_png(self.here / "a.png", 2, 2, [RED + WHITE, WHITE + WHITE])
        samples.write_png(self.here / "b.png", 2, 2, [RED + RED, WHITE + WHITE])
        self.assertEqual(samples.difference(self.here / "a.png", self.here / "b.png", self.here / "d.png"), 0.25)
        _, _, marked = samples.read_png(self.here / "d.png")
        self.assertEqual(marked[0][4:8], b"\xe0\x10\x10\xff")
        self.assertNotEqual(marked[0][:4], b"\xe0\x10\x10\xff")


class CompareTest(unittest.TestCase):
    def folder(self, maps: dict, pictures: dict) -> Path:
        here = Path(tempfile.mkdtemp())
        for name, rows in pictures.items():
            samples.write_png(here / f"{name}.png", len(rows[0]) // 4, len(rows), rows)
        entries = {name: {"error": entry} if isinstance(entry, str) and entry.startswith("Error") else {"sha256": samples.sha256_of(here / f"{name}.png")}
                   for name, entry in maps.items()}
        (here / samples.MANIFEST).write_text(json.dumps({"maps": entries}), encoding="utf-8")
        return here

    def test_each_sample_is_same_differs_or_cannot_be_compared(self):
        first = self.folder({"a": "", "b": "", "c": ""}, {"a": [RED], "b": [RED], "c": [RED]})
        second = self.folder({"a": "", "b": "", "c": "Error: engine"}, {"a": [RED], "b": [WHITE]})
        found = dict(samples.compare(first, second))
        self.assertEqual(found["a"], "same")
        self.assertTrue(found["b"].startswith("differs: 100.000%"))
        self.assertTrue((second / "diff-b.png").exists())
        self.assertIn("Error: engine", found["c"])


if __name__ == "__main__":
    unittest.main()
