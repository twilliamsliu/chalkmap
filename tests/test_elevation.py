import struct
import tempfile
import unittest
from pathlib import Path

from geomaps import contours, tm
from geomaps import elevation as dem

WEST, NORTH, PIXEL = 250000.0, 2700000.0, 20.0


def float_tiff(path: Path, rows: list, bits: int = 32, sample_format: int = 3, compression: int = 1) -> None:
    """A little-endian TIFF laid out like the ministry's file: one row per strip, 32-bit float samples."""
    width, height = len(rows[0]), len(rows)
    data = b"".join(struct.pack(f"<{width}f", *row) for row in rows)
    offsets = [8 + 4 * width * r for r in range(height)]
    offsets_at = 8 + len(data)
    directory_at = offsets_at + 4 * height
    tags = [(256, 3, 1, width), (257, 3, 1, height), (258, 3, 1, bits), (259, 3, 1, compression),
            (273, 4, height, offsets_at), (278, 3, 1, 1), (339, 3, 1, sample_format)]
    with open(path, "wb") as f:
        f.write(b"II*\x00" + struct.pack("<I", directory_at) + data + struct.pack(f"<{height}I", *offsets))
        f.write(struct.pack("<H", len(tags)) + b"".join(struct.pack("<HHII", *tag) for tag in tags) + b"\x00" * 4)
    path.with_suffix(".tfw").write_text(f"{PIXEL}\n0\n0\n-{PIXEL}\n{WEST}\n{NORTH}\n")


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.source, self.target = self.folder / "source.tif", self.folder / "out" / "dem_20m.tif"

    def convert(self, rows: list, **layout) -> dem.Report:
        float_tiff(self.source, rows, **layout)
        return dem.convert(self.source, self.target)

    def window(self) -> contours.Grid:
        west, south = tm.to_lon_lat(WEST - 100, NORTH - 100)
        east, north = tm.to_lon_lat(WEST + 100, NORTH + 100)
        return contours.read_window(self.target, [west, south, east, north], 1)

    def test_heights_are_rounded_to_whole_metres(self):
        self.convert([[10.4, 10.5, 3947.46], [0.0, -5.35, 99.5], [1.0, 2.0, 3.0]])
        grid = self.window()
        self.assertEqual((grid.width, grid.height), (3, 3))
        self.assertEqual(list(grid.z[6:9]), [10.0, 11.0, 3947.0])          # row 0 of a Grid is the south
        self.assertEqual(list(grid.z[3:6]), [0.0, -5.0, 100.0])

    def test_missing_samples_stay_missing(self):
        self.convert([[-32767.0, 5.0, float("nan")], [1.0, 2.0, 3.0], [1.0, 2.0, 3.0]])
        top = list(self.window().z[6:9])
        self.assertEqual(top, [contours.NODATA, 5.0, contours.NODATA])

    def test_infinite_samples_are_missing(self):
        # math.floor(inf) raises OverflowError: one such sample used to fail the whole run.
        report = self.convert([[float("inf"), 5.0, float("-inf")], [1.0, 2.0, 3.0], [1.0, 2.0, 3.0]])
        self.assertEqual(list(self.window().z[6:9]), [contours.NODATA, 5.0, contours.NODATA])
        self.assertEqual((report.missing, report.highest), (2, 5))

    def test_a_damaged_model_is_an_elevation_error_when_read(self):
        # The page is told what is wrong with the elevation data, not that something unexpected happened.
        self.convert([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0, 8.0, 9.0]])
        whole, world = self.target.read_bytes(), self.target.with_suffix(".tfw").read_text()
        for damage in ("cut", "no tags", "world words", "world short"):
            with self.subTest(damage):
                self.target.write_bytes(whole[:12] if damage == "cut" else whole)
                if damage == "no tags":
                    self.target.write_bytes(whole[:4] + (len(whole) - 6).to_bytes(4, "little") + whole[8:-6] + b"\x00\x00" + whole[-4:])
                self.target.with_suffix(".tfw").write_text({"world words": "not numbers", "world short": "20\n0\n0"}.get(damage, world))
                with self.assertRaises(contours.ElevationError):
                    self.window()

    def test_report_counts_and_names_the_source(self):
        report = self.convert([[-32767.0, 5.4, 7.0], [1.0, 2.0, 3.0], [1.0, 2.0, 3.0]])
        self.assertEqual((report.width, report.height, report.missing), (3, 3, 1))
        self.assertEqual((report.lowest, report.highest), (1, 7))
        self.assertEqual(len(report.source_sha256), 64)

    def test_world_file_is_carried_over(self):
        self.convert([[1.0, 2.0], [3.0, 4.0]])
        self.assertEqual(self.target.with_suffix(".tfw").read_text(), self.source.with_suffix(".tfw").read_text())

    def test_other_layouts_are_refused(self):
        for layout in ({"bits": 16}, {"sample_format": 2}, {"compression": 5}):
            with self.subTest(layout), self.assertRaises(dem.SourceError):
                self.convert([[1.0, 2.0], [3.0, 4.0]], **layout)
        self.assertFalse(self.target.exists())

    def test_missing_world_file_is_refused(self):
        float_tiff(self.source, [[1.0, 2.0], [3.0, 4.0]])
        self.source.with_suffix(".tfw").unlink()
        with self.assertRaises(dem.SourceError):
            dem.convert(self.source, self.target)


if __name__ == "__main__":
    unittest.main()
