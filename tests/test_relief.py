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
