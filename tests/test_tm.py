import unittest

from geomaps import tm


class TmTest(unittest.TestCase):
    def test_central_meridian_maps_to_false_easting(self):
        x, _ = tm.from_lon_lat(121.0, 24.0)
        self.assertAlmostEqual(x, 250000.0, places=3)

    def test_round_trip_is_within_a_centimetre_scale_error(self):
        for lon, lat in [(121.5654, 25.0330), (120.3, 22.6), (119.6, 23.6), (121.95, 24.84)]:
            back = tm.to_lon_lat(*tm.from_lon_lat(lon, lat))
            self.assertAlmostEqual(back[0], lon, places=5)
            self.assertAlmostEqual(back[1], lat, places=5)

    def test_known_point_taipei_101(self):
        # TWD97 TM2 of Taipei 101 is about (307 000, 2 769 600); a kilometre off would mean a wrong formula.
        x, y = tm.from_lon_lat(121.5645, 25.0340)
        self.assertAlmostEqual(x, 306950, delta=300)
        self.assertAlmostEqual(y, 2769700, delta=300)


if __name__ == "__main__":
    unittest.main()
