import unittest
from array import array

from geomaps import contours


def grid_of(rows: list, cell: float = 20.0) -> contours.Grid:
    """A grid from rows listed north to south, as one reads a map."""
    flat = array("f", [v for row in reversed(rows) for v in row])
    return contours.Grid(len(rows[0]), len(rows), cell, 250000.0, 2700000.0, flat)


class CellSegmentsTest(unittest.TestCase):
    def test_flat_cell_has_no_contour(self):
        self.assertEqual(contours.cell_segments(1, 1, 1, 1, 5), [])
        self.assertEqual(contours.cell_segments(9, 9, 9, 9, 5), [])

    def test_one_high_corner_cuts_its_two_edges(self):
        self.assertEqual(contours.cell_segments(9, 1, 1, 1, 5), [("S", "W")])

    def test_saddle_is_split_by_the_cell_mean(self):
        low_centre = contours.cell_segments(6, 1, 6, 1, 5)       # mean 3.5, below the level
        high_centre = contours.cell_segments(9, 4, 9, 4, 5)      # mean 6.5, above it
        self.assertEqual(len(low_centre), 2)
        self.assertNotEqual(sorted(low_centre), sorted(high_centre))


class TraceTest(unittest.TestCase):
    def test_a_peak_gives_one_closed_ring(self):
        grid = grid_of([[0, 0, 0, 0, 0], [0, 4, 4, 4, 0], [0, 4, 9, 4, 0], [0, 4, 4, 4, 0], [0, 0, 0, 0, 0]])
        lines = contours.stitch(contours.trace(grid, 5, [])[5])
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0][0], lines[0][-1])

    def test_sea_level_is_not_a_contour(self):
        grid = grid_of([[-2, -2, -2], [-2, 3, -2], [-2, -2, -2]])
        self.assertEqual(contours.trace(grid, 5, []), {})

    def test_cells_touching_missing_data_are_skipped(self):
        n = contours.NODATA
        grid = grid_of([[0, 0, n], [0, 9, n], [0, 0, n]])
        keys = {key for pair in contours.trace(grid, 5, []).get(5, []) for key in pair}
        self.assertTrue(all(c < 2 for c, _, _ in keys))

    def test_supplementary_level_is_added_below_the_first_contour(self):
        grid = grid_of([[0, 0, 0], [0, 30, 0], [0, 0, 0]])
        self.assertEqual(sorted(contours.trace(grid, 50, [10, 20])), [10, 20])

    def test_crossing_is_interpolated_along_the_edge(self):
        grid = grid_of([[0, 0], [0, 10]])                        # south row is 0, 10
        self.assertAlmostEqual(contours.crossing(grid, (0, 0, 0), 2.5)[0], 0.25)


class FeaturesTest(unittest.TestCase):
    def test_kinds_and_labels(self):
        rows = [[0] * 9 for _ in range(9)]
        for r in range(1, 8):
            for c in range(1, 8):
                rows[r][c] = 60
        for r in range(3, 6):
            for c in range(3, 6):
                rows[r][c] = 260
        result = contours.features(grid_of(rows), 50, [20])
        kinds = {f["properties"]["ELEV"]: f["properties"]["KIND"] for f in result}
        self.assertEqual(kinds[20], contours.SUPPLEMENTARY)
        self.assertEqual(kinds[50], contours.REGULAR)
        self.assertEqual(kinds[250], contours.INDEX)
        labels = {f["properties"]["ELEV"]: f["properties"]["LABEL"] for f in result}
        self.assertEqual((labels[50], labels[250], labels[20]), ("", "250", "20"))

    def test_coordinates_are_degrees_near_taiwan(self):
        rows = [[0, 0, 0, 0], [0, 9, 9, 0], [0, 9, 9, 0], [0, 0, 0, 0]]
        lon, lat = contours.features(grid_of(rows), 5, [])[0]["geometry"]["coordinates"][0]
        self.assertTrue(120.9 < lon < 121.1 and 24.3 < lat < 24.5)


class PlanningTest(unittest.TestCase):
    def test_small_area_keeps_full_resolution(self):
        self.assertEqual(contours.step_for([121.45, 24.96, 121.67, 25.21]), 1)

    def test_whole_island_is_thinned(self):
        self.assertGreaterEqual(contours.step_for([120.0, 21.8, 122.1, 25.4]), 4)

    def test_coarser_grids_refuse_fine_intervals(self):
        self.assertEqual(contours.smallest_interval(1), 10)
        self.assertGreaterEqual(contours.smallest_interval(8), 100)


if __name__ == "__main__":
    unittest.main()
