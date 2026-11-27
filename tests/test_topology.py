import unittest

from geomaps import topology


def square(x0: float, y0: float, x1: float, y1: float, wiggle: float = 0.0) -> list:
    """A closed ring round a box, with a slight bend in the middle of its right side."""
    mid = (y0 + y1) / 2
    return [[x0, y0], [x1, y0], [x1 + wiggle, mid], [x1, y1], [x0, y1], [x0, y0]]


def feature(*rings) -> dict:
    return {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": list(rings)}}


def edges(features: list) -> dict:
    count: dict = {}
    for f in features:
        for polygon in f["geometry"]["coordinates"]:
            for ring in polygon:
                for a, b in zip(ring, ring[1:]):
                    key = tuple(sorted([tuple(a), tuple(b)]))
                    count[key] = count.get(key, 0) + 1
    return count


class SimplifyTest(unittest.TestCase):
    def test_douglas_peucker_keeps_the_ends_and_what_bends_more_than_the_tolerance(self):
        line = [(0, 0), (1, 0.01), (2, 0), (3, 1), (4, 0)]
        self.assertEqual(topology.douglas_peucker(line, 0.1), [(0, 0), (2, 0), (3, 1), (4, 0)])

    def test_a_shared_border_is_thinned_the_same_on_both_sides(self):
        # Two boxes side by side share the line x = 1, bent slightly in the middle: both drop the bend alike.
        left = feature(square(0, 0, 1, 1, wiggle=0.001))
        right_ring = [[1, 0], [2, 0], [2, 1], [1, 1], [1.001, 0.5], [1, 0]]
        thinned = topology.simplify([left, feature(right_ring)], 0.01)
        self.assertEqual(len(thinned), 2)
        self.assertNotIn([1.001, 0.5], thinned[0]["geometry"]["coordinates"][0][0])
        self.assertNotIn([1.001, 0.5], thinned[1]["geometry"]["coordinates"][0][0])
        # Every edge is either on the outside (once) or shared (twice): no slivers, no gaps.
        self.assertTrue(set(edges(thinned).values()) <= {1, 2})
        self.assertIn(2, edges(thinned).values())

    def test_an_enclave_and_the_hole_it_fills_stay_the_same_ring(self):
        hole = [[1, 1], [1, 2], [1.5, 2.001], [2, 2], [2, 1], [1, 1]]
        outer = feature([[0, 0], [3, 0], [3, 3], [0, 3], [0, 0]], hole)
        inner = feature(list(reversed(hole)))
        thinned = topology.simplify([outer, inner], 0.01)
        hole_kept = thinned[0]["geometry"]["coordinates"][0][1]
        inner_kept = thinned[1]["geometry"]["coordinates"][0][0]
        self.assertEqual(sorted(map(tuple, hole_kept[:-1])), sorted(map(tuple, inner_kept[:-1])))

    def test_rings_too_small_to_see_are_dropped_and_features_left_empty_go(self):
        speck = feature([[5, 5], [5.0001, 5], [5.0001, 5.0001], [5, 5]])
        thinned = topology.simplify([feature(square(0, 0, 1, 1)), speck], 0.001, smallest=1e-6)
        self.assertEqual(len(thinned), 1)


if __name__ == "__main__":
    unittest.main()
