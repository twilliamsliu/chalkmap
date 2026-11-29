"""The locator map: a small map of all Taiwan in a corner of the sheet, with a box round what the map shows."""
import json
import unittest
from pathlib import Path

from geomaps import catalog, layout, recipe, sheet, translate
from geomaps.recipe import RecipeError

HOME = [119.3, 21.9, 122.1, 25.35]


def commands(job) -> list:
    """The job's commands as (name, params)."""
    out = []
    for at in range(0, len(job.commands), 2):
        name, _, params = job.commands[at + 1].partition("=")
        out.append((name, json.loads(params) if params else {}))
    return out


class SizeTest(unittest.TestCase):
    FRAME = sheet.Rect(12, 33, 186, 244)

    def test_it_shows_home_and_whatever_the_map_shows(self):
        self.assertEqual(sheet.locator_bounds(HOME, (120.5, 24.0, 121.0, 24.5)), HOME)
        self.assertEqual(sheet.locator_bounds(HOME, (118.2, 24.3, 118.5, 24.6)), [118.2, 21.9, 122.1, 25.35])

    def test_it_is_as_wide_as_its_size_and_as_tall_as_what_it_shows(self):
        widths = [sheet.locator_size(HOME, size, self.FRAME)[0] for size in sheet.SIZES]
        self.assertEqual(widths, [sheet.LOCATOR_WIDTHS[size] for size in sheet.SIZES])
        width, height = sheet.locator_size(HOME, "medium", self.FRAME)
        self.assertGreater(height, width)                     # Taiwan is taller than it is wide
        wide_width, wide_height = sheet.locator_size([118.0, 21.9, 122.1, 25.35], "medium", self.FRAME)
        self.assertLess(wide_height, height)

    def test_it_never_takes_much_of_a_small_frame(self):
        small = sheet.Rect(12, 30, 50, 40)
        width, height = sheet.locator_size(HOME, "large", small)
        self.assertLessEqual(width, small.w * 0.4)
        self.assertLessEqual(height, small.h * sheet.LOCATOR_MOST_H)


class RecipeTest(unittest.TestCase):
    def test_it_is_off_unless_asked_for_and_keeps_its_corner_and_size(self):
        cat = catalog.load()
        plain = recipe.normalize({}, cat)
        self.assertFalse(plain["show"]["locator"])
        self.assertEqual(plain["locator"], {"position": "top-left", "size": "medium"})
        asked = recipe.normalize({"show": {"locator": True}, "locator": {"position": "bottom-right", "size": "large"}}, cat)
        self.assertEqual((asked["show"]["locator"], asked["locator"]), (True, {"position": "bottom-right", "size": "large"}))

    def test_a_corner_or_size_it_does_not_know_is_refused(self):
        cat = catalog.load()
        for wrong in ({"position": "middle"}, {"size": "huge"}, {"size": 2}):
            with self.assertRaises(RecipeError, msg=wrong):
                recipe.normalize({"locator": {"position": "top-left", "size": "medium", **wrong}}, cat)


class ComposeTest(unittest.TestCase):
    FRAME = sheet.Rect(12, 33, 186, 244)
    LOCATOR = layout.Locator(Path("land.geojson"), HOME, "EPSG:3826")

    def _compose(self, show=True, position="top-left", insets=(), locator=LOCATOR, **changes):
        base = recipe.normalize({}, catalog.load())
        given = {**base, "show": {**base["show"], "locator": show}, "locator": {"position": position, "size": "medium"}, **changes}
        job = layout.Job()
        layout.compose(given, job, layout.COLOURS[given["colour"]], self.FRAME, sheet.View([120.65, 24.15], 600000),
                       layout.Legend("圖例", [("swatch", "#ffffff", "未滿 200")]), Path("out.png"), 80, list(insets), locator=locator)
        return job

    def _places(self, job) -> dict:
        return {e["key"]: sheet.Rect(e["x"], e["y"], e["w"], e["h"]) for e in job.meta["elements"]}

    def test_it_is_drawn_from_a_second_map_with_a_box_round_the_main_frame(self):
        found = commands(self._compose())
        names = [name for name, _ in found]
        self.assertLess(names.index("map.new"), names.index("layout.new"))           # the map exists before the sheet asks for it
        self.assertEqual(found[names.index("map.activate")][1], {"name": layout.MAIN_MAP})
        self.assertLess(names.index("map.new"), names.index("map.activate"))
        added = [p for n, p in found if n == "layer.addData"]
        self.assertEqual(added, [{"path": "land.geojson", "name": "locator_land"}])
        frames = [p for n, p in found if n == "layout.addFrame"]
        self.assertEqual([f.get("map") for f in frames], [None, sheet.LOCATOR_MAP])
        indicator = next(p for n, p in found if n == "layout.addElement" and p["kind"] == "extentIndicator")
        made = [n for n, _ in found if n in ("layout.addElement", "layout.addFrame")]
        self.assertEqual(indicator["of"], made.index("layout.addFrame") + 1)         # the main frame, by its number on the sheet
        self.assertEqual(indicator["color"], layout.COLOURS["colour"]["highlight"])

    def test_it_is_reported_in_the_corner_asked_for_and_inside_the_frame(self):
        for position in sheet.CORNERS:
            box = self._places(self._compose(position=position))["locator"]
            self.assertTrue(sheet.inside(box, self.FRAME), position)
            self.assertEqual(box.y < self.FRAME.y + self.FRAME.h / 2, position.startswith("top"), position)
            self.assertEqual(box.x > self.FRAME.x + self.FRAME.w / 2, position.endswith("right"), position)

    def test_nothing_else_lies_over_it(self):
        for position in sheet.CORNERS:
            for legend in sheet.LEGEND_POSITIONS:
                base = recipe.normalize({}, catalog.load())
                places = self._places(self._compose(position=position, legend={**base["legend"], "position": legend}))
                others = [places[key] for key in ("legend", "northArrow", "scaleBar")]
                self.assertFalse(any(sheet.overlap(places["locator"], other) for other in others), (position, legend))

    def test_it_is_left_out_when_off_or_with_nothing_to_draw_it_from(self):
        for job in (self._compose(show=False), self._compose(locator=None)):
            self.assertNotIn("locator", self._places(job))
            self.assertNotIn("map.new", [name for name, _ in commands(job)])

    def test_a_black_and_white_map_has_a_grey_locator(self):
        found = commands(self._compose(colour="grey"))
        land = next(p for n, p in found if n == "layer.color" and p["layer"] == "locator_land")
        self.assertEqual(land["color"], layout.LOCATOR_LAND["colour"][1] + "ff")
        indicator = next(p for n, p in found if n == "layout.addElement" and p["kind"] == "extentIndicator")
        self.assertEqual(indicator["color"], layout.COLOURS["grey"]["highlight"])


class BuildTest(unittest.TestCase):
    def test_a_sheet_of_taiwan_has_one_and_a_canvas_does_not(self):
        cat = catalog.load()
        given = recipe.normalize({"show": {"locator": True}, "view": {"center": [120.65, 24.15], "scale": 600000}}, cat)
        sheet_job = translate.build(given, cat, Path("out.png"), 80)
        self.assertIn("locator", [e["key"] for e in sheet_job.meta["elements"]])
        added = [p for n, p in commands(sheet_job) if n == "layer.addData"]
        self.assertEqual(added[0]["path"], str(catalog.COUNTIES_FILE))
        canvas_job = translate.build(given, cat, Path("out.png"), 80, canvas=(200, 150))
        self.assertNotIn("map.new", [n for n, _ in commands(canvas_job)])

    def test_a_world_map_has_none(self):
        cat = catalog.load()
        given = recipe.normalize({"base": "world", "show": {"locator": True}}, cat, [])
        job = translate.build(given, cat, Path("out.png"), 80)
        self.assertNotIn("map.new", [n for n, _ in commands(job)])


if __name__ == "__main__":
    unittest.main()
