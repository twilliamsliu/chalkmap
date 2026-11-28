import unittest

from geomaps import catalog, climate, layout, recipe, tm
from tests.test_recipe import CAT

GRID = {"step": 0.05, "period": [1991, 2020],
        "cells": {(121.0, 24.0): (20.0, 2000), (121.05, 24.0): (22.0, 3000), (121.0, 24.05): (18.0, None)}}


class ValueTest(unittest.TestCase):
    def test_a_grid_point_is_its_own_value_and_between_them_it_is_weighed(self):
        self.assertAlmostEqual(climate.value_at(GRID, 121.0, 24.0, 0), 20.0)
        self.assertAlmostEqual(climate.value_at(GRID, 121.025, 24.0, 0), 21.0)
        self.assertAlmostEqual(climate.value_at(GRID, 121.025, 24.0, 1), 2500)

    def test_points_without_a_value_are_left_out_and_nowhere_near_any_is_none(self):
        self.assertAlmostEqual(climate.value_at(GRID, 121.0, 24.025, 1), 2000)      # the point north has no rain
        self.assertIsNone(climate.value_at(GRID, 118.0, 22.0, 0))


class PictureTest(unittest.TestCase):
    def test_inside_the_area_cells_take_their_class_colour_and_outside_they_are_white(self):
        west, south = tm.from_lon_lat(121.0, 24.0)
        square = [(west, south), (west + 4000, south), (west + 4000, south + 4000), (west, south + 4000), (west, south)]
        colours = ["#000000", "#ff0000", "#0000ff"]
        rows, corner = climate.picture(GRID, 0, [19, 21], colours, [120.99, 23.99, 121.06, 24.06], [[square]])
        pixels = {bytes(row[n:n + 3]) for row in rows for n in range(0, len(row), 3)}
        self.assertIn(climate.WHITE, pixels)
        self.assertTrue(pixels & {b"\x00\x00\x00", b"\xff\x00\x00", b"\x00\x00\xff"})
        self.assertEqual(len(corner), 3)


class RecipeTest(unittest.TestCase):
    def test_a_climate_map_is_off_by_default_and_draws_rain_or_temperature(self):
        self.assertEqual(recipe.normalize({}, CAT)["climate"], {"show": False, "element": "rain"})
        self.assertEqual(recipe.normalize({"climate": {"show": True, "element": "temp"}}, CAT)["climate"]["element"], "temp")
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"climate": {"element": "wind"}}, CAT)

    def test_it_is_credited_and_takes_the_place_of_the_figures(self):
        r = {"base": "taiwan", "counties": {"fill": "density", "level": "county"}, "contours": {"show": False}, "rivers": {"show": False},
             "data": {"source": "density", "credit": ""}, "climate": {"show": True}}
        sources = layout.sources_of(r)
        self.assertIn(catalog.SOURCE_CLIMATE, sources)
        self.assertNotIn(catalog.SOURCE_POPULATION, sources)


if __name__ == "__main__":
    unittest.main()
