import json
import tempfile
import unittest
from pathlib import Path

from geomaps import catalog, sheet, translate
from geomaps.recipe import RecipeError


class HelpersTest(unittest.TestCase):
    def test_sql_list_escapes_quotes(self):
        self.assertEqual(translate.sql_list(["臺北市", "o'x"]), "'臺北市', 'o''x'")

    def test_density_classes_stop_at_the_densest_county_drawn(self):
        # The engine closes the last class at the largest value it is given, so it makes no class above that.
        self.assertEqual(translate.density_class_count([9164.4, 59.8]), 5)       # Taipei is past every bound
        self.assertEqual(translate.density_class_count([1291.5, 115.0]), 4)      # central Taiwan: nothing reaches 2,000
        self.assertEqual(translate.density_class_count([68.1, 59.8]), 1)         # the east: all under 200
        self.assertEqual(translate.density_class_count([1000.0]), 3)             # on a bound: that bound closes the class
        self.assertEqual(translate.density_class_count([None, 484.4]), 2)

    def test_density_classes_with_nothing_to_colour(self):
        self.assertEqual(translate.density_class_count([]), 0)
        self.assertEqual(translate.density_class_count([None]), 0)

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



class SheetElementsTest(unittest.TestCase):
    """Where each element of the sheet is, as the editor is told, so a click on the preview can find it."""

    FRAME = sheet.Rect(12, 33, 186, 244)

    def _elements(self, legend_rows=(("swatch", "#ffffff", "未滿 200"),), insets=(), **changes) -> dict:
        show = {"title": True, "subtitle": True, "northArrow": True, "scaleBar": True, "legend": True,
                "sources": True, "graticule": False, **changes.pop("show", {})}
        recipe = {"base": "taiwan", "page": {"width": 210, "height": 297}, "show": show, "title": "標題", "subtitle": "副標題",
                  "font": "Noto Sans TC", "view": None, "counties": {"fill": "plain"}, "contours": {"show": False},
                  "rivers": {"show": False}, "legend": {"position": "bottom-left", "layout": "vertical"}, **changes}
        job = translate.Job()
        translate.compose(recipe, job, translate.COLOURS["colour"], self.FRAME, sheet.View([121.0, 23.7], 2000000),
                          translate.Legend("圖例", list(legend_rows)), Path("out.png"), 80, list(insets))
        found = {}
        for element in job.meta["elements"]:
            found.setdefault(element["key"], []).append(element)
        return found

    def test_every_shown_element_is_reported_once(self) -> None:
        found = self._elements()
        self.assertEqual(sorted(found), ["legend", "northArrow", "scaleBar", "sources", "subtitle", "title"])
        self.assertTrue(all(len(places) == 1 for places in found.values()))

    def test_places_are_on_the_page_in_millimetres(self) -> None:
        for places in self._elements().values():
            for place in places:
                self.assertGreaterEqual(place["x"], 0)
                self.assertGreaterEqual(place["y"], 0)
                self.assertLessEqual(place["x"] + place["w"], 210)
                self.assertLessEqual(place["y"] + place["h"], 297)
                self.assertGreater(place["w"] * place["h"], 0)

    def test_furniture_lies_inside_the_map_frame(self) -> None:
        found, f = self._elements(), self.FRAME
        for key in ("northArrow", "scaleBar", "legend"):
            place = found[key][0]
            self.assertTrue(f.x <= place["x"] and place["x"] + place["w"] <= f.x + f.w, key)
            self.assertTrue(f.y <= place["y"] and place["y"] + place["h"] <= f.y + f.h, key)

    def test_hidden_or_empty_elements_are_left_out(self) -> None:
        found = self._elements(show={"northArrow": False, "sources": False, "title": False}, subtitle="")
        self.assertEqual(sorted(found), ["legend", "scaleBar"])
        self.assertNotIn("legend", self._elements(legend_rows=()))

    def test_each_inset_frame_is_reported(self) -> None:
        found = self._elements(insets=[("金門", [118.3, 24.4], 400000), ("馬祖", [119.9, 26.2], 400000)])
        self.assertEqual(len(found["insets"]), 2)


    def _legend_at(self, position: str, layout: str = "vertical", **more) -> dict:
        return {key: places[0] for key, places in self._elements(legend={"position": position, "layout": layout}, **more).items()}

    def test_the_legend_goes_to_the_corner_asked_for(self):
        frame = self.FRAME
        for position in sheet.LEGEND_POSITIONS:
            box = self._legend_at(position)["legend"]
            self.assertEqual(box["y"] < frame.y + frame.h / 2, position.startswith("top"), position)
            self.assertEqual(box["x"] > frame.x + frame.w / 2, position.endswith("right"), position)

    def test_nothing_lies_over_the_legend_wherever_it_is(self):
        rows = [("swatch", "#ffffff", f"第 {n} 級，每平方公里若干人") for n in range(7)]
        for position in sheet.LEGEND_POSITIONS:
            for layout in sheet.LEGEND_LAYOUTS:
                found = {key: places[0] for key, places in self._elements(legend_rows=rows, legend={"position": position, "layout": layout}).items()}
                box = sheet.Rect(*(found["legend"][k] for k in "xywh"))
                for key in ("northArrow", "scaleBar"):
                    other = sheet.Rect(*(found[key][k] for k in "xywh"))
                    self.assertFalse(translate.overlap(box, other), (position, layout, key))

    def test_furniture_stays_on_the_map_however_large_the_legend(self):
        rows = [("swatch", "#ffffff", f"第 {n} 級") for n in range(60)]      # taller than the frame
        for position in sheet.LEGEND_POSITIONS:
            found = {key: places[0] for key, places in self._elements(legend_rows=rows, legend={"position": position, "layout": "vertical"}).items()}
            for key in ("northArrow", "scaleBar"):
                self.assertTrue(translate.inside(sheet.Rect(*(found[key][k] for k in "xywh")), self.FRAME), (position, key))
            self.assertGreaterEqual(found["legend"]["y"], self.FRAME.y)

    def test_a_legend_on_the_right_stays_clear_of_the_inset_maps(self):
        found = self._elements(legend={"position": "top-right", "layout": "vertical"}, insets=[("金門", [118.3, 24.4], 500000)])
        box = sheet.Rect(*(found["legend"][0][k] for k in "xywh"))
        for inset in found["insets"]:
            self.assertFalse(translate.overlap(box, sheet.Rect(*(inset[k] for k in "xywh"))))


class SourcesTest(unittest.TestCase):
    """Every data set drawn is credited, and the credits stay on the sheet."""

    def _recipe(self, width: float = 210, **layers) -> dict:
        return {"base": "taiwan", "page": {"width": width, "height": 297}, "title": "", "subtitle": "",
                "show": {"title": False, "subtitle": False, "sources": True},
                "counties": {"fill": layers.get("fill", "plain")}, "contours": {"show": layers.get("contours", False)},
                "rivers": {"show": layers.get("rivers", False)}}

    def test_only_what_is_drawn_is_credited(self) -> None:
        self.assertEqual(translate.sources_of(self._recipe()), [catalog.SOURCE_BOUNDARY])
        self.assertEqual(translate.sources_of(self._recipe(fill="density", contours=True, rivers=True)),
                         [catalog.SOURCE_BOUNDARY, catalog.SOURCE_POPULATION, catalog.SOURCE_ELEVATION, catalog.SOURCE_RIVERS])
        self.assertEqual(translate.sources_of({"base": "world"}), [catalog.SOURCE_WORLD_BORDERS, catalog.SOURCE_WORLD_NAMES])

    def test_every_line_fits_between_the_margins(self) -> None:
        for width in (210, 148, 297):
            recipe = self._recipe(width, fill="density", contours=True, rivers=True)
            lines = translate.source_lines(recipe)
            self.assertEqual("".join(lines).count("："), 4)
            for line in lines:
                self.assertLessEqual(sheet.text_width(line, sheet.SOURCE_SIZE), width - 2 * sheet.MARGIN)

    def test_more_lines_take_room_from_the_map(self) -> None:
        one, many = self._recipe(), self._recipe(fill="density", contours=True, rivers=True)
        extra = len(translate.source_lines(many)) - len(translate.source_lines(one))
        self.assertGreater(extra, 0)
        self.assertAlmostEqual(translate.frame_of(one).h - translate.frame_of(many).h, extra * sheet.SOURCE_LINE_H)

    def test_hidden_sources_take_no_room(self) -> None:
        recipe = self._recipe()
        recipe["show"]["sources"] = False
        self.assertEqual(translate.source_lines(recipe), [])
        self.assertAlmostEqual(translate.frame_of(recipe).h, 297 - 2 * sheet.MARGIN)



class NamePointsTest(unittest.TestCase):
    def points(self, features: list) -> Path:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        file = Path(folder.name) / "names_x.geojson"
        file.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
        return file

    def test_no_name_in_view_adds_no_layer(self):
        # The engine makes no layer from a file without features, so renaming one would fail the whole drawing.
        job = translate.Job(data=[], commands=[])
        translate.add_name_points(job, self.points([]), "names", ["--cmd", "label"], 3)
        self.assertEqual((job.data, job.commands), ([], []))

    def test_names_in_view_are_loaded_and_renamed(self):
        point = {"type": "Feature", "properties": {"LABEL": "臺北市"}, "geometry": {"type": "Point", "coordinates": [121.5, 25.0]}}
        file = self.points([point])
        job = translate.Job(data=[], commands=[])
        translate.add_name_points(job, file, "names", ["--cmd", "label"], 3)
        self.assertEqual(job.data, [file])
        self.assertIn('layer.rename={"layer": "names_x", "name": "names"}', job.commands)


if __name__ == "__main__":
    unittest.main()
