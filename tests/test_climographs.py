import unittest
from unittest import mock

from geomaps import catalog, climographs, layout, recipe, sheet
from tests.test_recipe import CAT

FRAME = sheet.Rect(10, 20, 190, 250)
STATION = {"name": "臺北", "lon": 121.5, "lat": 25.0, "rain": [100.0] * 11 + [1000.0], "temperature": [-10.0] + [20.0] * 11}


class DrawTest(unittest.TestCase):
    def test_a_station_in_the_frame_gets_its_dot_card_bars_and_line(self):
        paper = sheet.Sheet("Noto Sans TC", 210, 297)
        before = len(paper.commands)
        boxes = climographs.draw(paper, [STATION], lambda lon, lat: (100.0, 100.0), FRAME, "#222222", False)
        self.assertEqual(len(boxes), 1)
        added = " ".join(paper.commands[before:])
        self.assertIn("臺北", added)
        self.assertIn("2,100 mm", added)                 # the year's rain, the wettest month cut at the top of the scale
        self.assertGreater(added.count("layout.addElement"), 12 + 11)

    def test_a_station_outside_the_frame_is_left_out(self):
        paper = sheet.Sheet("Noto Sans TC", 210, 297)
        self.assertEqual(climographs.draw(paper, [STATION], lambda lon, lat: (5.0, 5.0), FRAME, "#222222", False), [])

    def test_a_chart_by_the_right_edge_goes_left_and_stays_in_the_frame(self):
        box = climographs.box_for((199.0, 21.0), FRAME)
        self.assertLess(box.x + box.w, 199.0)
        self.assertGreaterEqual(box.y, FRAME.y)


class RecipeTest(unittest.TestCase):
    def test_stations_are_off_by_default_and_unknown_ones_refused(self):
        with mock.patch.object(catalog, "station_names", return_value=["臺北", "臺中"]):
            r = recipe.normalize({"stations": {"show": True, "names": ["臺中", "臺北"]}}, CAT)
            self.assertEqual(r["stations"], {"show": True, "names": ["臺北", "臺中"]})
            with self.assertRaises(recipe.RecipeError):
                recipe.normalize({"stations": {"names": ["東京"]}}, CAT)

    def test_they_are_credited_when_drawn(self):
        r = {"base": "taiwan", "counties": {"fill": "plain", "level": "county"}, "contours": {"show": False}, "rivers": {"show": False},
             "data": {"source": "density"}, "stations": {"show": True, "names": ["臺北"]}}
        self.assertIn(catalog.SOURCE_STATIONS, layout.sources_of(r))


if __name__ == "__main__":
    unittest.main()
