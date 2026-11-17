"""County outlines for the page's pointer: thinning the rings and laying them on the sheet."""
import unittest

from geomaps import outlines, sheet, tm


def square(west: float, south: float, side: float) -> list:
    return [[west, south], [west + side, south], [west + side, south + side], [west, south + side], [west, south]]


def county(name: str, *rings) -> dict:
    return {"type": "Feature", "properties": {"COUNTYNAME": name},
            "geometry": {"type": "MultiPolygon", "coordinates": [[ring] for ring in rings]}}


class SimplifyTest(unittest.TestCase):
    def test_points_on_a_straight_run_are_dropped_and_corners_kept(self):
        line = [[0, 0], [1, 0.00001], [2, 0], [3, 0.00001], [4, 0], [4, 4]]
        self.assertEqual(outlines.simplify(line, 0.001), [[0, 0], [4, 0], [4, 4]])

    def test_a_closed_ring_keeps_its_shape(self):
        ring = square(121, 24, 1)
        self.assertEqual(outlines.simplify(ring, 0.0002), ring)

    def test_short_lines_come_back_as_they_are(self):
        self.assertEqual(outlines.simplify([[0, 0], [1, 1]], 0.1), [[0, 0], [1, 1]])


class SimplifiedTest(unittest.TestCase):
    def test_a_county_in_several_pieces_is_one_entry(self):
        features = [county("甲", square(121, 24, 0.5)), county("甲", square(122, 24, 0.5)), county("乙", square(120, 23, 0.5))]
        found = outlines.simplified(features)
        self.assertEqual([(entry["name"], len(entry["rings"])) for entry in found], [("甲", 2), ("乙", 1)])

    def test_a_hole_is_kept_as_a_ring_of_its_own(self):
        ring, hole = square(121, 24, 1), square(121.4, 24.4, 0.2)
        feature = {"type": "Feature", "properties": {"COUNTYNAME": "外"}, "geometry": {"type": "Polygon", "coordinates": [ring, hole]}}
        self.assertEqual(outlines.simplified([feature])[0]["rings"], [ring, hole])

    def test_a_speck_smaller_than_the_tolerance_is_left_out(self):
        found = outlines.simplified([county("甲", square(121, 24, 0.5), square(122, 24, 0.00001))])
        self.assertEqual(len(found[0]["rings"]), 1)


class OnPageTest(unittest.TestCase):
    FRAME = sheet.Rect(10, 20, 100, 200)

    def test_the_view_centre_lands_on_the_middle_of_the_frame(self):
        view = sheet.View([121.0, 24.0], 1_000_000)
        placed = outlines.on_page([{"name": "甲", "rings": [[[121.0, 24.0], [121.1, 24.0], [121.0, 24.1], [121.0, 24.0]]]}], view, self.FRAME)
        self.assertEqual(placed[0]["rings"][0][0], [60.0, 120.0])

    def test_east_is_right_north_is_up_and_distances_follow_the_scale(self):
        view = sheet.View([121.0, 24.0], 1_000_000)
        ring = [[121.0, 24.0], [121.1, 24.0], [121.0, 24.1], [121.0, 24.0]]
        (x0, y0), (x1, y1), (x2, y2), _ = outlines.on_page([{"name": "甲", "rings": [ring]}], view, self.FRAME)[0]["rings"][0]
        east = tm.from_lon_lat(121.1, 24.0)[0] - tm.from_lon_lat(121.0, 24.0)[0]
        self.assertAlmostEqual(x1 - x0, east / 1000, places=1)     # a metre is a thousandth of a millimetre at 1 : 1,000,000
        self.assertLess(y2, y0)
        self.assertAlmostEqual(x2, x0, places=1)

    def test_what_lies_wholly_outside_the_frame_is_left_out(self):
        view = sheet.View([121.0, 24.0], 100_000)
        far = {"name": "遠", "rings": [square(125, 28, 0.1)]}
        near = {"name": "近", "rings": [square(120.99, 23.99, 0.02)]}
        self.assertEqual([c["name"] for c in outlines.on_page([far, near], view, self.FRAME)], ["近"])


if __name__ == "__main__":
    unittest.main()
