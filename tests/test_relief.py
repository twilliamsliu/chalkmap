import struct
import unittest
from array import array

from geomaps import contours, relief


def grid(width: int, height: int, cell: float = 10.0) -> contours.Grid:
    return contours.Grid(width, height, cell, 0.0, 0.0, array("f", [100.0]) * (width * height))


def square(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


class MaskTest(unittest.TestCase):
    def kept(self, g):
        return {(c, r) for r in range(g.height) for c in range(g.width) if g.z[r * g.width + c] > -999}

    def test_cells_outside_the_area_are_blanked(self):
        g = grid(10, 10)
        relief.mask(g, [[square(15, 15, 55, 55)]])
        self.assertEqual(self.kept(g), {(c, r) for c in range(2, 6) for r in range(2, 6)})

    def test_a_hole_is_outside_but_a_county_filling_it_is_inside(self):
        g = grid(10, 10)
        outer = [square(5, 5, 95, 95), square(35, 35, 65, 65)]       # 新竹縣, with 新竹市's hole
        relief.mask(g, [outer])
        self.assertNotIn((5, 5), self.kept(g))
        g = grid(10, 10)
        relief.mask(g, [outer, [square(35, 35, 65, 65)]])            # and 新竹市 itself
        self.assertIn((5, 5), self.kept(g))
        self.assertIn((1, 1), self.kept(g))


class TiffTest(unittest.TestCase):
    def test_the_window_carries_its_place_in_tm2_in_its_own_tags(self):
        g = contours.Grid(2, 3, 20.0, 1000.0, 5000.0, array("f", [1.0, 2.0, 3.0, 4.0, -9999.0, 6.0]))
        data = relief.tiff(g.width, relief.heights(g), 990.0, 5050.0, 20.0)
        self.assertEqual(data[:4], b"II*\x00")
        at = struct.unpack("<I", data[4:8])[0]
        count = struct.unpack("<H", data[at:at + 2])[0]
        tags = {t: (k, n, v) for t, k, n, v in struct.iter_unpack("<HHII", data[at + 2:at + 2 + 12 * count])}
        _, _, place = tags[relief.TAG_TIEPOINT]
        self.assertEqual(struct.unpack("<6d", data[place:place + 48])[3:5], (990.0, 5050.0))
        _, n, keys = tags[relief.TAG_GEOKEYS]
        self.assertIn(3826, struct.unpack(f"<{n}H", data[keys:keys + 2 * n]))
        self.assertEqual([t for t in tags], sorted(tags))
        # North first: the top row is the grid's last, and a missing height is the no-data value.
        self.assertEqual(list(relief.heights(g)[0]), [relief.MISSING, 6])


if __name__ == "__main__":
    unittest.main()


class AlignmentTest(unittest.TestCase):
    def test_after_an_odd_number_of_pixel_bytes_every_offset_is_even(self):
        data = relief.tiff(1, [b"\x01\x02\x03"], 0.0, 0.0, 1.0, samples=3, bits=8, signed=False, nodata=None)
        at = struct.unpack("<I", data[4:8])[0]
        self.assertEqual(at % 2, 0)
        count = struct.unpack("<H", data[at:at + 2])[0]
        for tag, kind, n, value in struct.iter_unpack("<HHII", data[at + 2:at + 2 + 12 * count]):
            if tag in (relief.TAG_PIXEL_SCALE, relief.TAG_TIEPOINT, relief.TAG_GEOKEYS):
                self.assertEqual(value % 2, 0, tag)

    def test_a_short_no_data_value_is_kept_in_its_entry(self):
        data = relief.tiff(1, [array("h", [5])], 0.0, 0.0, 1.0, nodata=0)
        at = struct.unpack("<I", data[4:8])[0]
        count = struct.unpack("<H", data[at:at + 2])[0]
        entries = {t: (n, v) for t, _, n, v in struct.iter_unpack("<HHII", data[at + 2:at + 2 + 12 * count])}
        self.assertEqual(entries[relief.TAG_NODATA], (2, int.from_bytes(b"0\x00\x00\x00", "little")))


TAIWAN = [119.95, 21.85, 122.05, 25.35]
TAIPEI = [121.45, 24.95, 121.67, 25.21]


class DetailTest(unittest.TestCase):
    """How fine the relief is: as the output shows it by default, never past what memory allows."""

    def test_auto_follows_the_output_so_a_preview_is_coarse_and_an_export_fine(self):
        preview, export = relief.steps(TAIWAN, 700.0), relief.steps(TAIWAN, 160.0)
        self.assertGreater(preview["auto"], export["auto"])
        self.assertEqual(export["auto"] * relief.PIXEL, 160.0)

    def test_fast_is_never_finer_than_auto_and_never_more_than_before(self):
        for ground in (700.0, 160.0, 20.0):
            s = relief.steps(TAIWAN, ground)
            self.assertGreaterEqual(s["fast"], s["auto"])
            self.assertLessEqual(relief.cells(TAIWAN, s["fast"]), contours.MAX_CELLS * 1.05)

    def test_fine_is_the_models_own_20_m_where_memory_allows(self):
        self.assertEqual(relief.steps(TAIPEI, 160.0)["fine"], 1)
        whole = relief.steps(TAIWAN, 160.0)["fine"]
        self.assertGreater(whole, 1)                                  # the whole island at 20 m is too many cells
        self.assertLessEqual(relief.cells(TAIWAN, whole), relief.SAFE_CELLS)

    def test_no_detail_passes_the_safe_number_of_cells(self):
        for bounds in (TAIWAN, TAIPEI):
            for ground in (1.0, 20.0, 160.0):
                for step in relief.steps(bounds, ground).values():
                    self.assertLessEqual(relief.cells(bounds, step), relief.SAFE_CELLS)

    def test_a_small_area_is_at_20_m_already(self):
        s = relief.steps(TAIPEI, 20.0)
        self.assertEqual((s["auto"], s["fine"]), (1, 1))
