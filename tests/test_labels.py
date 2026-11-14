import unittest

from geomaps import labels

SQUARE = [[0, 0], [10, 0], [10, 10], [0, 10]]


class ClipTest(unittest.TestCase):
    def test_ring_inside_is_unchanged(self):
        self.assertEqual(labels.clip(SQUARE, (-1, -1, 11, 11)), SQUARE)

    def test_ring_outside_is_empty(self):
        self.assertEqual(labels.clip(SQUARE, (20, 20, 30, 30)), [])

    def test_ring_is_cut_to_the_rectangle(self):
        cut = labels.clip(SQUARE, (5, 0, 20, 10))
        self.assertAlmostEqual(labels.area(cut), 50)
        self.assertTrue(all(5 <= x <= 10 for x, _ in cut))


class GeometryTest(unittest.TestCase):
    def test_area_ignores_winding(self):
        self.assertEqual(labels.area(SQUARE), labels.area(list(reversed(SQUARE))))

    def test_contains(self):
        self.assertTrue(labels.contains(SQUARE, 5, 5))
        self.assertFalse(labels.contains(SQUARE, 15, 5))

    def test_thin_caps_the_point_count(self):
        ring = [[i, i] for i in range(5000)]
        self.assertLessEqual(len(labels.thin(ring)), labels.MAX_RING_POINTS * 2)
        self.assertEqual(labels.thin(SQUARE), SQUARE)


class VisiblePointTest(unittest.TestCase):
    def test_point_is_the_middle_of_a_square(self):
        x, y = labels.visible_point([[SQUARE]], (-5, -5, 15, 15))
        self.assertAlmostEqual(x, 5, delta=0.5)
        self.assertAlmostEqual(y, 5, delta=0.5)

    def test_point_moves_into_the_visible_part(self):
        # Only the east third of the square shows: its name must be there, not at the square's centre.
        x, y = labels.visible_point([[SQUARE]], (7, 0, 30, 10))
        self.assertTrue(7 < x < 10 and 0 < y < 10)

    def test_point_avoids_a_hole(self):
        # A ring-shaped county around another one (New Taipei around Taipei): the name is not in the hole.
        hole = [[3, 3], [7, 3], [7, 7], [3, 7]]
        x, y = labels.visible_point([[SQUARE, hole]], (-5, -5, 15, 15))
        self.assertFalse(3 <= x <= 7 and 3 <= y <= 7)
        self.assertTrue(labels.contains(SQUARE, x, y))

    def test_the_largest_visible_part_carries_the_name(self):
        islet = [[20, 0], [21, 0], [21, 1], [20, 1]]
        x, _ = labels.visible_point([[islet], [SQUARE]], (-5, -5, 30, 15))
        self.assertLess(x, 10)

    def test_nothing_visible_gives_no_point(self):
        self.assertIsNone(labels.visible_point([[SQUARE]], (50, 50, 60, 60)))

    def test_a_sliver_is_not_named(self):
        self.assertIsNone(labels.visible_point([[SQUARE]], (9.99, 0, 500, 500)))

    def test_a_small_county_whole_in_view_is_still_named(self):
        # Chiayi City is a few thousandths of a regional view; it must not be dropped as a sliver.
        city = [[5, 5], [5.5, 5], [5.5, 5.5], [5, 5.5]]
        self.assertIsNotNone(labels.visible_point([[city]], (0, 0, 15, 15)))


class ThinShapeTest(unittest.TestCase):
    def test_a_shape_thinner_than_the_search_grid_is_named_on_itself(self):
        # A river channel: long, bent and far narrower than a grid cell of its bounding box.
        channel = [[0, 0], [100, 0], [100, 100], [99.9, 100], [99.9, 0.1], [0, 0.1]]
        x, y = labels.visible_point([[channel]], (-10, -10, 110, 110))
        self.assertTrue(min(abs(x - px) + abs(y - py) for px, py in channel) < 1e-9)


class LineTest(unittest.TestCase):
    RIVER = [[0, 5], [10, 5], [20, 5], [30, 5]]

    def test_segment_is_cut_to_the_rectangle(self):
        self.assertEqual(labels.clip_segment([0, 5], [10, 5], (4, 0, 6, 10)), ([4.0, 5.0], [6.0, 5.0]))
        self.assertIsNone(labels.clip_segment([0, 5], [10, 5], (4, 6, 6, 10)))
        self.assertIsNone(labels.clip_segment([0, 5], [0, 9], (4, 0, 6, 10)))

    def test_name_goes_to_the_middle_of_the_visible_stretch(self):
        x, y = labels.visible_line_point([self.RIVER], (12, 0, 28, 10))
        self.assertAlmostEqual(x, 20)
        self.assertAlmostEqual(y, 5)

    def test_a_line_that_leaves_and_returns_is_named_on_its_longer_stretch(self):
        bend = [[0, 5], [3, 5], [3, 50], [8, 50], [8, 5], [30, 5]]
        x, _ = labels.visible_line_point([bend], (0, 0, 30, 10))
        self.assertGreater(x, 8)

    def test_a_line_barely_in_view_is_not_named(self):
        self.assertIsNone(labels.visible_line_point([self.RIVER], (29.9, 0, 200, 200)))
        self.assertIsNone(labels.visible_line_point([self.RIVER], (0, 50, 30, 60)))

    def test_feature_point_reads_each_geometry_type(self):
        rect = (-5, -5, 35, 15)
        self.assertIsNotNone(labels.feature_point({"type": "Polygon", "coordinates": [SQUARE]}, rect))
        self.assertIsNotNone(labels.feature_point({"type": "MultiPolygon", "coordinates": [[SQUARE]]}, rect))
        self.assertIsNotNone(labels.feature_point({"type": "LineString", "coordinates": self.RIVER}, rect))
        self.assertIsNotNone(labels.feature_point({"type": "MultiLineString", "coordinates": [self.RIVER]}, rect))
        self.assertIsNone(labels.feature_point({"type": "Point", "coordinates": [1, 1]}, rect))


class LabelPointsTest(unittest.TestCase):
    def test_only_visible_features_get_a_point_with_their_names(self):
        far = [[p[0] + 100, p[1]] for p in SQUARE]
        features = [{"properties": {"LABEL": "甲", "NUM": "1", "other": 9}, "geometry": {"type": "MultiPolygon", "coordinates": [[SQUARE]]}},
                    {"properties": {"LABEL": "乙", "NUM": "2"}, "geometry": {"type": "MultiPolygon", "coordinates": [[far]]}}]
        result = labels.label_points(features, (-5, -5, 15, 15))
        self.assertEqual([f["properties"] for f in result["features"]], [{"LABEL": "甲", "NUM": "1"}])
        self.assertEqual(result["features"][0]["geometry"]["type"], "Point")


    def test_names_closer_than_the_gap_are_thinned_keeping_the_one_that_shows_more(self):
        line = lambda y, x1: {"properties": {"LABEL": str(y)}, "geometry": {"type": "LineString", "coordinates": [[0, y], [x1, y]]}}
        long_low, short_near, long_far = line(10, 100), line(11, 40), line(60, 100)
        crowded = labels.label_points([short_near, long_low, long_far], (0, 0, 100, 100), ("LABEL",), gap=0.3)
        self.assertEqual(sorted(f["properties"]["LABEL"] for f in crowded["features"]), ["10", "60"])
        every = labels.label_points([short_near, long_low, long_far], (0, 0, 100, 100), ("LABEL",))
        self.assertEqual(len(every["features"]), 3)


class RecentreTest(unittest.TestCase):
    def feature(self, kind, coordinates):
        return {"properties": {"LABEL": "x"}, "geometry": {"type": kind, "coordinates": coordinates}}

    def test_parts_either_side_of_the_date_line_end_up_next_to_each_other(self):
        # Russia in the source: the main part to 180, and the far east from -180 on.
        main = [[100, 60], [180, 60], [180, 70], [100, 70]]
        tip = [[-180, 60], [-170, 60], [-170, 70], [-180, 70]]
        moved = labels.recentre([self.feature("MultiPolygon", [[main], [tip]])], 150)[0]["geometry"]["coordinates"]
        self.assertEqual([x for x, _ in moved[1][0]], [180, 190, 190, 180])

    def test_a_part_straddling_the_seam_is_dropped(self):
        # Centred on 150 the map's edge is at 30 W; a ring across it would be torn in two.
        across = [[-40, 0], [-20, 0], [-20, 10], [-40, 10]]
        clear = [[0, 0], [10, 0], [10, 10], [0, 10]]
        moved = labels.recentre([self.feature("MultiPolygon", [[across], [clear]])], 150)
        self.assertEqual(len(moved[0]["geometry"]["coordinates"]), 1)
        self.assertEqual(labels.recentre([self.feature("Polygon", [across])], 150), [])

    def test_points_come_back_in_ordinary_longitudes(self):
        tip = [[-180, 60], [-170, 60], [-170, 70], [-180, 70]]
        moved = labels.recentre([self.feature("Polygon", [tip])], 150)
        point = labels.label_points(moved, (170, 50, 200, 80), ("LABEL",))["features"][0]["geometry"]["coordinates"]
        self.assertTrue(-180 <= point[0] <= -170)


if __name__ == "__main__":
    unittest.main()
