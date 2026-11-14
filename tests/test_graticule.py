import unittest

from geomaps import graticule


class StepTest(unittest.TestCase):
    def test_whole_world_gets_thirty_degree_lines(self):
        self.assertEqual(graticule.step_for(360), 30)

    def test_a_closer_view_gets_finer_lines(self):
        self.assertEqual(graticule.step_for(60), 5)
        self.assertEqual(graticule.step_for(8), 1)


class LinesTest(unittest.TestCase):
    def test_meridians_skip_the_one_on_the_seam(self):
        # A map centred on 150 E has its edge at 30 W.
        lons = {line[0][0] for line in graticule.meridians(30, -30)}
        self.assertNotIn(-30, lons)
        self.assertEqual(len(lons), 11)
        self.assertEqual(len(graticule.meridians(30, 180)), 11)

    def test_meridians_stop_short_of_the_poles(self):
        lats = [lat for _, lat in graticule.meridians(30, 180)[0]]
        self.assertEqual((min(lats), max(lats)), (-graticule.POLAR_LIMIT, graticule.POLAR_LIMIT))

    def test_no_parallel_piece_jumps_across_the_map(self):
        for line in graticule.parallels(30, -30):
            for a, b in zip(line, line[1:]):
                self.assertLess(abs(b[0] - a[0]), 180)

    def test_a_recentred_parallel_is_two_pieces_and_a_greenwich_one_is_one(self):
        self.assertEqual(len([l for l in graticule.parallels(30, -30) if l[0][1] == 0]), 2)
        self.assertEqual(len([l for l in graticule.parallels(30, 180) if l[0][1] == 0]), 1)

    def test_parallels_include_the_equator_but_not_the_poles(self):
        lats = {line[0][1] for line in graticule.parallels(30, 180)}
        self.assertEqual(lats, {-60, -30, 0, 30, 60})

    def test_collection_is_geojson_lines(self):
        result = graticule.collection(30, 150)
        self.assertEqual({f["geometry"]["type"] for f in result["features"]}, {"LineString"})
        self.assertEqual({f["properties"]["KIND"] for f in result["features"]}, {"meridian", "parallel"})


if __name__ == "__main__":
    unittest.main()
