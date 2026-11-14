import unittest

from geomaps import translate
from geomaps.recipe import RecipeError


class HelpersTest(unittest.TestCase):
    def test_sql_list_escapes_quotes(self):
        self.assertEqual(translate.sql_list(["臺北市", "o'x"]), "'臺北市', 'o''x'")

    def test_grey_ramp_runs_light_to_dark(self):
        ramp = translate.grey_ramp(0, 100, 5)
        self.assertEqual((ramp[0], ramp[-1], len(ramp)), ("#ffffff", "#000000", 5))
        self.assertEqual(ramp, sorted(ramp, reverse=True))

    def test_auto_interval_grows_with_the_area(self):
        taipei = translate.auto_interval([121.45, 24.96, 121.67, 25.21])
        island = translate.auto_interval([120.0, 21.8, 122.1, 25.4])
        self.assertLess(taipei, island)
        self.assertEqual(island, 500)

    def test_too_fine_an_interval_for_a_large_area_is_refused(self):
        recipe = {"contours": {"interval": 10}}
        with self.assertRaises(RecipeError):
            translate.contour_plan(recipe, [120.0, 21.8, 122.1, 25.4])

    def test_small_area_gets_supplementary_levels(self):
        interval, extra = translate.contour_plan({"contours": {"interval": 50}}, [121.45, 24.96, 121.67, 25.21])
        self.assertEqual((interval, extra), (50, [10, 20]))


if __name__ == "__main__":
    unittest.main()
