import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from geomaps import catalog, layout, recipe, sheet, translate
from geomaps.recipe import RecipeError


class HelpersTest(unittest.TestCase):
    def test_sql_list_escapes_quotes(self):
        self.assertEqual(layout.sql_list(["臺北市", "o'x"]), "'臺北市', 'o''x'")

    def test_a_ramp_of_as_many_colours_is_itself_and_others_run_between_its_ends(self):
        five = catalog.PALETTES["藍"]
        self.assertEqual(translate.resample(five, 5), five)
        for count in (2, 3, 4, 6, 7):
            ramp = translate.resample(five, count)
            self.assertEqual((len(ramp), ramp[0], ramp[-1]), (count, five[0], five[-1]), count)
        self.assertEqual(translate.resample(five, 3)[1], five[2])
        self.assertEqual(translate.resample(["#000000", "#ffffff"], 3), ["#000000", "#808080", "#ffffff"])
        self.assertEqual(translate.resample(five, 1), [five[2]])

    def test_a_grey_ramp_of_one_class_is_its_light_end(self):
        self.assertEqual(translate.grey_ramp(10, 80, 1), ["#e6e6e6"])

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
                  "rivers": {"show": False}, "legend": {"position": "bottom-left", "layout": "vertical"}, "colour": "colour", "notes": [],
                  "northArrow": {"position": "top-right", "style": "classic", "size": "medium", "colour": sheet.FURNITURE_COLOUR},
                  "scaleBar": {"position": "bottom-right", "style": "alternating", "size": "medium", "units": "auto", "divisions": 0,
                               "colour": sheet.FURNITURE_COLOUR}, **changes}
        job = layout.Job()
        layout.compose(recipe, job, layout.COLOURS["colour"], self.FRAME, sheet.View([121.0, 23.7], 2000000),
                          layout.Legend("圖例", list(legend_rows)), Path("out.png"), 80, list(insets))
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
        self.assertEqual(sorted(found), ["legend", "scaleBar", "sources"])       # the sources stay, whatever the switch says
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
                    self.assertFalse(sheet.overlap(box, other), (position, layout, key))

    def test_furniture_stays_on_the_map_however_large_the_legend(self):
        rows = [("swatch", "#ffffff", f"第 {n} 級") for n in range(60)]      # taller than the frame
        for position in sheet.LEGEND_POSITIONS:
            found = {key: places[0] for key, places in self._elements(legend_rows=rows, legend={"position": position, "layout": "vertical"}).items()}
            for key in ("northArrow", "scaleBar"):
                self.assertTrue(sheet.inside(sheet.Rect(*(found[key][k] for k in "xywh")), self.FRAME), (position, key))
            self.assertGreaterEqual(found["legend"]["y"], self.FRAME.y)

    def test_wherever_the_three_are_put_nothing_overlaps_and_all_stay_on_the_map(self):
        rows = [("swatch", "#ffffff", f"第 {n} 級") for n in range(5)]
        insets = [("金門", [118.3, 24.4], 500000), ("馬祖", [119.9, 26.2], 500000)]
        base = {"style": "classic", "colour": sheet.FURNITURE_COLOUR}
        bar = {"style": "alternating", "units": "auto", "divisions": 0, "colour": sheet.FURNITURE_COLOUR}
        for with_insets in ([], insets):
            for legend_at in sheet.CORNERS:
                for arrow_at in sheet.CORNERS:
                    for bar_at in sheet.CORNERS:
                        for size in sheet.SIZES:
                            found = self._elements(legend_rows=rows, insets=with_insets,
                                                   legend={"position": legend_at, "layout": "vertical"},
                                                   northArrow={**base, "position": arrow_at, "size": size},
                                                   scaleBar={**bar, "position": bar_at, "size": size})
                            boxes = [(key, sheet.Rect(*(e[k] for k in "xywh"))) for key, places in found.items()
                                     if key in ("legend", "northArrow", "scaleBar", "insets") for e in places]
                            case = (bool(with_insets), legend_at, arrow_at, bar_at, size)
                            for at, (key, rect) in enumerate(boxes):
                                self.assertTrue(sheet.inside(rect, self.FRAME), (case, key))
                                for other_key, other in boxes[at + 1:]:
                                    self.assertFalse(sheet.overlap(rect, other), (case, key, other_key))

    def test_on_a_small_sheet_the_scale_bar_is_never_wider_than_the_map(self):
        frame = sheet.Rect(12, 12, 50, 60)
        spot = sheet.place(frame, "bottom-right", *sheet.BAR_SIZES["large"], [])
        self.assertTrue(sheet.inside(spot, frame))

    def test_with_no_room_left_it_is_still_drawn_in_its_corner(self):
        frame = sheet.Rect(0, 0, 100, 100)
        spot = sheet.place(frame, "top-left", 20, 20, [sheet.Rect(0, 0, 100, 100)])
        self.assertEqual((spot.x, spot.y), (sheet.CORNER_INSET, sheet.CORNER_INSET))

    def test_only_what_differs_from_the_engines_own_look_is_said(self):
        recipe = {"colour": "colour",
                  "northArrow": {"position": "top-right", "style": "star", "size": "large", "colour": "#aa0000"},
                  "scaleBar": {"position": "bottom-left", "style": "line", "size": "small", "units": "kilometers", "divisions": 4,
                               "colour": sheet.FURNITURE_COLOUR}}
        self.assertEqual(layout.furniture_look(recipe, "northArrow"), {"style": "star", "fill": "#aa0000ff", "outline": "#aa0000"})
        self.assertEqual(layout.furniture_look(recipe, "scaleBar"), {"style": "line", "units": "kilometers", "divisions": 4})

    def test_a_black_and_white_map_keeps_its_furniture_black(self):
        recipe = {"colour": "grey", "northArrow": {"style": "classic", "colour": "#ffee00"},
                  "scaleBar": {"style": "alternating", "units": "auto", "divisions": 0, "colour": "#ffee00"}}
        self.assertEqual(layout.furniture_look(recipe, "northArrow"), {"style": "classic"})
        self.assertEqual(layout.furniture_look(recipe, "scaleBar"), {"style": "alternating"})

    def test_a_legend_on_the_right_stays_clear_of_the_inset_maps(self):
        found = self._elements(legend={"position": "top-right", "layout": "vertical"}, insets=[("金門", [118.3, 24.4], 500000)])
        box = sheet.Rect(*(found["legend"][0][k] for k in "xywh"))
        for inset in found["insets"]:
            self.assertFalse(sheet.overlap(box, sheet.Rect(*(inset[k] for k in "xywh"))))


class SourcesTest(unittest.TestCase):
    """Every data set drawn is credited, and the credits stay on the sheet."""

    def _recipe(self, width: float = 210, **layers) -> dict:
        return {"base": "taiwan", "page": {"width": width, "height": 297}, "title": "", "subtitle": "",
                "show": {"title": False, "subtitle": False, "sources": True},
                "counties": {"fill": layers.get("fill", "plain"), "level": layers.get("level", "county")},
                "contours": {"show": layers.get("contours", False)},
                "rivers": {"show": layers.get("rivers", False)},
                "data": {"source": layers.get("source", "density"), "credit": layers.get("credit", "")}}

    def test_only_what_is_drawn_is_credited(self) -> None:
        licence = catalog.SOURCE_OPEN_LICENCE
        self.assertEqual(layout.sources_of(self._recipe()), [catalog.SOURCE_BOUNDARY, licence])
        self.assertEqual(layout.sources_of(self._recipe(fill="density", contours=True, rivers=True)),
                         [catalog.SOURCE_BOUNDARY, catalog.SOURCE_POPULATION, catalog.source_elevation(), catalog.source_rivers(), licence])
        # The word on the licence follows the open data and comes before what is not under it.
        self.assertEqual(layout.sources_of({"base": "world"}), [catalog.SOURCE_WORLD_NAMES, licence, catalog.SOURCE_WORLD_BORDERS])
        self.assertIn("政府資料開放授權條款第 1 版", licence)

    def test_an_added_overlay_is_credited_after_the_licence_and_one_that_comes_with_the_program_before(self) -> None:
        recipe = {**self._recipe(), "overlays": ["fault", "fault_inferred", "wetland"]}
        sources = layout.sources_of(recipe)
        licence = sources.index(catalog.SOURCE_OPEN_LICENCE)
        self.assertLess(sources.index(catalog.OVERLAY_OF["wetland"].source), licence)
        self.assertEqual(sources[licence + 1:], [catalog.OVERLAY_OF["fault"].source])        # the faults are not said to be open data, and are credited once

    def test_every_line_fits_between_the_margins(self) -> None:
        for width in (210, 148, 297):
            recipe = self._recipe(width, fill="density", contours=True, rivers=True)
            lines = layout.source_lines(recipe)
            self.assertEqual("".join(lines).count("："), 4)
            for line in lines:
                self.assertLessEqual(sheet.text_width(line, sheet.SOURCE_SIZE), width - 2 * sheet.MARGIN)

    def test_more_lines_take_room_from_the_map(self) -> None:
        one, many = self._recipe(), self._recipe(fill="density", contours=True, rivers=True)
        extra = len(layout.source_lines(many)) - len(layout.source_lines(one))
        self.assertGreater(extra, 0)
        self.assertAlmostEqual(layout.frame_of(one).h - layout.frame_of(many).h, extra * sheet.SOURCE_LINE_H)

    def test_the_sources_are_printed_whatever_the_switch_says(self) -> None:
        recipe = self._recipe()
        recipe["show"]["sources"] = False
        self.assertIn(catalog.SOURCE_BOUNDARY, layout.source_lines(recipe)[0])
        self.assertLess(layout.frame_of(recipe).h, 297 - 2 * sheet.MARGIN)

    def test_a_long_credit_is_broken_into_lines_that_fit_and_the_map_gives_them_room(self) -> None:
        recipe = self._recipe(width=105, fill="density", source="custom", credit="某某研究機構" * 30, contours=True, rivers=True)
        lines = layout.source_lines(recipe)
        self.assertGreater(len(lines), 6)
        for line in lines:
            self.assertLessEqual(sheet.text_width(line, sheet.SOURCE_SIZE), 105 - 2 * sheet.MARGIN)
        frame = layout.frame_of(recipe)
        self.assertAlmostEqual(frame.y + frame.h + sheet.footer_height(len(lines)), 297 - sheet.MARGIN)       # the lines end at the margin, under the map

    def test_a_sheet_the_sources_leave_no_room_on_is_refused_with_a_reason(self) -> None:
        recipe = self._recipe(width=62, fill="density", source="custom", credit="長" * 190, contours=True, rivers=True)
        recipe["page"]["height"] = 80
        with self.assertRaises(translate.RecipeError) as refused:
            layout.frame_of(recipe)
        self.assertIn("紙張太小", str(refused.exception))


    def test_the_users_own_figures_are_credited_as_the_user_says_or_not_at_all(self) -> None:
        self.assertNotIn(catalog.SOURCE_POPULATION, layout.sources_of(self._recipe(fill="density", source="custom")))
        credited = layout.sources_of(self._recipe(fill="density", source="custom", credit="主計總處（2025 年）"))
        self.assertEqual(credited[-2:], [catalog.SOURCE_OPEN_LICENCE, "資料：主計總處（2025 年）"])        # after the licence: the user's figures are not said to be under it
        self.assertEqual(layout.sources_of(self._recipe(fill="plain", source="custom", credit="不該出現")), [catalog.SOURCE_BOUNDARY, catalog.SOURCE_OPEN_LICENCE])


class TownSourcesTest(SourcesTest):
    def test_the_townships_figures_are_credited_to_their_own_office(self) -> None:
        for source in ("density", "aging", "dependency"):
            self.assertEqual(layout.sources_of(self._recipe(fill="density", level="town", source=source)),
                             [catalog.SOURCE_BOUNDARY, catalog.SOURCE_POPULATION_TOWNS, catalog.SOURCE_OPEN_LICENCE])
        self.assertEqual(layout.sources_of(self._recipe(fill="density", level="town", source="factories"))[1], catalog.SOURCE_FACTORIES)
        self.assertEqual(layout.sources_of(self._recipe(fill="density", level="county", source="aging"))[1], catalog.SOURCE_POPULATION)


class ClassesTest(unittest.TestCase):
    """The counties drawn, sorted into classes by the recipe's figures."""

    PALETTE = {"level": "county", "palette": "橘紅", "grey": [5, 75], "custom": list(catalog.PALETTES["橘紅"])}

    def features(self, **densities) -> list:
        return [{"properties": {"COUNTYNAME": name, "density": density}} for name, density in densities.items()]

    def recipe(self, **data) -> dict:
        return {"colour": "colour", "counties": self.PALETTE,
                "data": {"source": "density", "values": {}, "title": "", "credit": "", "method": "manual", "classes": 5,
                         "breaks": list(catalog.DENSITY_BREAKS), **data}}

    def test_the_default_is_the_density_map_as_it_always_was(self):
        drawn = self.features(臺北市=9164.4, 彰化縣=1140.8, 宜蘭縣=209.6, 臺東縣=59.8)
        found = translate.classes_of(self.recipe(), None, drawn)
        self.assertEqual(found.title, catalog.DENSITY_TITLE)
        self.assertEqual(found.breaks, tuple(catalog.DENSITY_BREAKS))
        self.assertEqual(found.colours, tuple(catalog.PALETTES["橘紅"]))
        self.assertEqual(found.members, (("臺東縣",), ("宜蘭縣",), (), ("彰化縣",), ("臺北市",)))
        self.assertEqual([row[2] for row in found.rows], ["未滿 200", "200 – 499", "500 – 999", "1,000 – 1,999", "2,000 以上"])

    def test_the_figures_are_written_in_the_format_and_a_class_may_have_words_of_its_own(self):
        drawn = self.features(臺北市=9164.4, 臺東縣=59.8)
        fmt = {"decimals": -1, "grouping": True, "scale": "", "unit": "人"}
        found = translate.classes_of(self.recipe(format=fmt, labels=["人煙稀少", "", "", "", ""]), None, drawn)
        self.assertEqual([row[2] for row in found.rows], ["人煙稀少", "200 – 499 人", "500 – 999 人", "1,000 – 1,999 人", "2,000 人以上"])

    def test_every_class_is_in_the_legend_even_when_the_area_reaches_only_some(self):
        # The east: all under 200. The engine's own colouring made one class of it and refused the other colours.
        found = translate.classes_of(self.recipe(), None, self.features(花蓮縣=68.1, 臺東縣=59.8))
        self.assertEqual(len(found.rows), 5)
        self.assertEqual([len(m) for m in found.members], [2, 0, 0, 0, 0])

    def test_the_users_figures_are_used_for_the_counties_that_have_them(self):
        drawn = self.features(臺北市=9164.4, 新北市=1900.0, 基隆市=2700.0)
        found = translate.classes_of(self.recipe(source="custom", values={"臺北市": 3, "新北市": 12, "高雄市": 99}, method="manual", breaks=[5, 10],
                                                 title="國小數"), None, drawn)
        self.assertEqual((found.title, found.breaks), ("國小數", (5, 10)))
        self.assertEqual(found.members, (("臺北市",), (), ("新北市",)))
        self.assertEqual(found.missing, ("基隆市",))
        self.assertEqual(found.rows[-1], ("swatch", translate.NO_DATA, "沒有資料"))
        self.assertEqual(len(found.colours), 3)

    def test_without_a_title_the_users_figures_get_a_plain_one(self):
        found = translate.classes_of(self.recipe(source="custom", values={"臺北市": 3}), None, self.features(臺北市=1.0))
        self.assertEqual(found.title, catalog.VALUES_TITLE)

    def test_a_method_works_out_its_own_breaks_and_as_many_colours(self):
        drawn = self.features(**{f"縣{n}": float(n * n) for n in range(1, 13)})
        for method in ("equal", "quantile", "natural"):
            for classes in range(2, 8):
                found = translate.classes_of(self.recipe(method=method, classes=classes), None, drawn)
                self.assertEqual(len(found.colours), len(found.breaks) + 1, (method, classes))
                self.assertLessEqual(len(found.breaks), classes - 1)
                self.assertEqual(sum(len(m) for m in found.members), 12)
                self.assertEqual(found.missing, ())

    def test_a_county_in_several_pieces_is_counted_once(self):
        drawn = [*self.features(高雄市=900.0), *self.features(高雄市=900.0), *self.features(屏東縣=290.0)]
        found = translate.classes_of(self.recipe(), None, drawn)
        self.assertEqual(found.members[2], ("高雄市",))

    def test_black_and_white_draws_the_classes_in_greys(self):
        recipe = {**self.recipe(method="equal", classes=3), "colour": "grey"}
        found = translate.classes_of(recipe, None, self.features(甲=1.0, 乙=2.0, 丙=3.0))
        self.assertEqual(found.colours, tuple(translate.grey_ramp(5, 75, 3)))

    def test_no_figures_at_all_is_no_classes_and_the_legend_says_only_that(self):
        found = translate.classes_of(self.recipe(source="custom", method="natural"), None, self.features(甲=1.0, 乙=2.0))
        self.assertEqual((found.breaks, found.colours, found.members, found.missing), ((), (), (), ("甲", "乙")))
        self.assertEqual(found.rows, [("swatch", translate.NO_DATA, "沒有資料")])

    def test_on_a_black_and_white_map_a_county_without_a_figure_is_white_which_no_class_is(self):
        recipe = {**self.recipe(source="custom", values={"甲": 1, "乙": 9}, method="equal", classes=7), "colour": "grey"}
        found = translate.classes_of(recipe, None, self.features(甲=0.0, 乙=0.0, 丙=0.0))
        self.assertEqual(found.no_data, layout.WHITE)
        self.assertNotIn(layout.WHITE, found.colours)

    def test_whole_figures_read_as_ranges_in_the_legend(self):
        found = translate.classes_of(self.recipe(source="custom", values={"甲": 3, "乙": 12}, breaks=[5, 10]), None, self.features(甲=0.0, 乙=0.0))
        self.assertEqual(found.labels, ("未滿 5", "5 – 9", "10 以上"))


class CountyCommandsTest(unittest.TestCase):
    """The engine commands for the counties: a layer for each class that has counties, under the borders."""

    def commands(self, classes, **counties) -> tuple:
        recipe = {"font": "Noto Sans TC", "view": {"center": [121, 24], "scale": 1}, "colour": "colour",
                  "counties": {"level": "county", "fill": "density" if classes else "plain", "borders": True, "borderWidth": 0.6, "labels": "none", "highlight": [], **counties}}
        out, fills = translate.county_commands(recipe, "area_x", layout.COLOURS["colour"], classes)
        return [c for c in out if c != "--cmd"], fills

    def classes(self, members, missing=()) -> translate.Classes:
        colours = tuple(f"#{n}{n}{n}{n}{n}{n}" for n in "abcdefg"[:len(members)])
        return translate.Classes("標題", tuple(range(1, len(members))), colours, tuple(tuple(m) for m in members), tuple(missing),
                                 tuple(str(n) for n in range(len(members))), translate.NO_DATA)

    def test_townships_are_filled_by_their_full_names_under_county_borders_merged_from_them(self):
        out, fills = self.commands(self.classes([["臺北市中正區"], ["基隆市中正區"]]), level="town")
        self.assertEqual(fills, ["class0", "class1"])
        joined = " ".join(out)
        self.assertIn('"field": "COUNTYNAME"', joined)
        self.assertIn("NAME IN ('臺北市中正區')", joined)
        self.assertIn(f'"layer": "{translate.TOWNS}"', joined)

    def test_each_class_with_counties_gets_a_layer_of_its_colour_and_empty_ones_none(self):
        out, fills = self.commands(self.classes([["甲", "乙"], [], ["丙"]]))
        self.assertEqual(fills, ["class0", "class2"])
        text = "\n".join(out)
        self.assertIn("""COUNTYNAME IN ('甲', '乙')""", text)
        self.assertIn('layer.color={"layer": "class0", "color": "#aaaaaaff"}', text)
        self.assertIn('layer.color={"layer": "class2", "color": "#ccccccff"}', text)
        self.assertNotIn("class1", text)
        self.assertNotIn("layer.symbology", text)

    def test_counties_without_a_figure_get_a_layer_of_their_own(self):
        out, fills = self.commands(self.classes([["甲"]], missing=["丁"]))
        self.assertEqual(fills, ["class0", "nodata"])
        self.assertIn('layer.color={"layer": "nodata", "color": "%sff"}' % translate.NO_DATA, "\n".join(out))

    def test_the_counties_themselves_keep_only_their_borders(self):
        out, _ = self.commands(self.classes([["甲"]]))
        self.assertIn('layer.noFill={"layer": "counties"}', out)
        self.assertIn('layer.outline={"layer": "counties", "color": "%sff", "width": 0.6}' % layout.COLOURS["colour"]["ink"], out)

    def test_a_name_with_a_quote_cannot_end_the_condition(self):
        out, _ = self.commands(self.classes([["o'x"]]))
        self.assertIn("COUNTYNAME IN ('o''x')", "\n".join(out))

    def test_a_map_not_coloured_by_figures_makes_no_class_layers(self):
        out, fills = self.commands(None)
        self.assertEqual(fills, [])
        self.assertNotIn("class", "\n".join(c for c in out if "exportFeatures" in c))


class NamePointsTest(unittest.TestCase):
    def points(self, features: list) -> Path:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        file = Path(folder.name) / "names_x.geojson"
        file.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
        return file

    def test_no_name_in_view_adds_no_layer(self):
        # The engine makes no layer from a file without features, so renaming one would fail the whole drawing.
        job = layout.Job(data=[], commands=[])
        layout.add_name_points(job, self.points([]), "names", ["--cmd", "label"], 3)
        self.assertEqual((job.data, job.commands), ([], []))

    def test_names_in_view_are_loaded_and_renamed(self):
        point = {"type": "Feature", "properties": {"LABEL": "臺北市"}, "geometry": {"type": "Point", "coordinates": [121.5, 25.0]}}
        file = self.points([point])
        job = layout.Job(data=[], commands=[])
        layout.add_name_points(job, file, "names", ["--cmd", "label"], 3)
        self.assertEqual(job.data, [file])
        self.assertIn('layer.rename={"layer": "names_x", "name": "names"}', job.commands)


if __name__ == "__main__":
    unittest.main()


class TownClassesTest(unittest.TestCase):
    """A map of townships: each is known by its full name, and the figures that come with it by their own property."""

    def recipe(self, **data) -> dict:
        return {"colour": "colour", "counties": {**ClassesTest.PALETTE, "level": "town"},
                "data": {"source": "aging", "values": {}, "title": "", "credit": "", "method": "manual", "classes": 5,
                         "breaks": [100, 150, 200, 300], **data}}

    def town(self, name: str, **figures) -> dict:
        return {"properties": {"COUNTYNAME": name[:3], "NAME": name, "density": 1000.0, **figures}}

    def test_the_built_in_figure_asked_for_is_the_one_used(self):
        drawn = [self.town("臺北市中正區", aging=180.0), self.town("基隆市中正區", aging=320.0), self.town("基隆市中正區", aging=320.0)]
        found = translate.classes_of(self.recipe(), None, drawn)
        self.assertEqual(found.title, catalog.FIGURES["aging"][1])
        self.assertEqual(found.members, ((), (), ("臺北市中正區",), (), ("基隆市中正區",)))

    def test_the_users_figures_are_found_by_the_full_name(self):
        drawn = [self.town("臺北市中正區"), self.town("基隆市中正區")]
        found = translate.classes_of(self.recipe(source="custom", values={"臺北市中正區": 5, "臺北市": 99}, breaks=[10]), None, drawn)
        self.assertEqual(found.members, (("臺北市中正區",), ()))
        self.assertEqual(found.missing, ("基隆市中正區",))


class OverlayTest(unittest.TestCase):
    """Roads and railways over the map: each picked from its file by its kind, in its look, with a legend row."""

    FILES = {catalog.TRANSPORT_LINES: "lines_x", catalog.TRANSPORT_STATIONS: "stations_x"}

    def commands(self, overlays, colour="colour"):
        recipe = {"colour": colour, "font": "Noto Sans TC", "overlays": overlays}
        out, rows, layers = translate.overlay_commands(recipe, self.FILES, layout.COLOURS[colour])
        return " ".join(c for c in out if c != "--cmd"), rows, layers

    def test_each_line_is_picked_by_its_kind_and_listed_in_the_legend(self):
        out, rows, layers = self.commands(["highway", "railway"])
        self.assertIn("KIND = 'highway'", out)
        self.assertIn('"dash": [4, 3]', out)
        self.assertEqual(layers, ["highway", "railway"])
        self.assertEqual([row[-1] for row in rows], ["國道", "鐵路（臺鐵、林鐵）"])
        self.assertIn('layer.remove={"layer": "lines_x"}', out)              # the cut file itself is not drawn

    def test_stations_are_those_of_the_lines_shown_and_none_without_them(self):
        out, rows, layers = self.commands(["hsr", "metro", "stations"])
        self.assertIn("KIND IN ('hsr', 'metro')", out)
        self.assertIn("stations", layers)
        self.assertEqual(len(rows), 2)                                     # a station is no row of the legend
        _, _, layers = self.commands(["highway", "stations"])
        self.assertNotIn("stations", layers)

    def test_a_black_and_white_map_draws_them_in_greys(self):
        out, _, _ = self.commands(["hsr"], colour="grey")
        self.assertIn('"color": "#333333"', out)

    def test_the_overlays_are_credited_once(self):
        recipe = {"base": "taiwan", "counties": {"fill": "plain", "level": "county"}, "contours": {"show": False},
                  "rivers": {"show": False}, "data": {"source": "density"}, "overlays": ["highway", "metro"]}
        self.assertEqual(layout.sources_of(recipe).count(catalog.SOURCE_TRANSPORT), 1)


class AreaOverlayTest(unittest.TestCase):
    def test_an_area_is_see_through_and_its_legend_swatch_is_as_it_shows_on_paper(self):
        recipe = {"colour": "colour", "font": "Noto Sans TC", "overlays": ["national_park"]}
        out, rows, layers = translate.overlay_commands(recipe, {catalog.NATURE_AREAS: "areas_x"}, layout.COLOURS["colour"])
        joined = " ".join(out)
        self.assertIn('"color": "#2f9e4433"', joined)
        self.assertIn("KIND = 'national_park'", joined)
        self.assertEqual(rows, [("swatch", translate.on_white("#2f9e4433"), "國家公園")])
        self.assertEqual(translate.on_white("#00000080"), "#7f7f7f")
        self.assertEqual(translate.on_white("#123456"), "#123456")


class EmptyOverlayTest(unittest.TestCase):
    def test_a_file_with_nothing_in_the_area_draws_nothing_and_breaks_nothing(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock
        with tempfile.TemporaryDirectory() as folder:
            empty, full = Path(folder) / "overlay_empty.geojson", Path(folder) / "overlay_full.geojson"
            empty.write_text(json.dumps({"type": "FeatureCollection", "features": []}))
            full.write_text(json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"KIND": "national_park"}, "geometry": None}]}))
            files = {catalog.TRANSPORT_LINES: empty, catalog.NATURE_AREAS: full}
            job = layout.Job()
            recipe = {"colour": "colour", "font": "Noto Sans TC", "overlays": ["national_park", "metro"]}
            with mock.patch.object(translate.prepare, "clipped_overlay", side_effect=lambda name, area: files[name]):
                rows, layers = translate.add_overlays(job, recipe, Path(folder) / "area.geojson", layout.COLOURS["colour"])
            self.assertEqual(layers, ["national_park"])
            self.assertEqual(job.data, [full])
            self.assertNotIn("metro", " ".join(job.commands))


class FaultTest(unittest.TestCase):
    def test_the_faults_bring_their_inferred_traces_dashed_and_the_legend_shows_both(self):
        self.assertEqual(catalog.drawn_overlays(["fault", "highway"]), ["fault", "fault_inferred", "highway"])      # under the roads
        recipe = {"colour": "colour", "font": "Noto Sans TC", "overlays": catalog.drawn_overlays(["fault"])}
        out, rows, layers = translate.overlay_commands(recipe, {catalog.FAULT_LINES: "faults_x"}, layout.COLOURS["colour"])
        self.assertEqual(layers, ["fault", "fault_inferred"])
        self.assertEqual(rows[0][-1], "活動斷層（觀察到的）")
        self.assertEqual(rows[1][3], [5, 3])
        self.assertNotIn("fault_inferred", catalog.OVERLAY_KEYS)          # never offered on its own

    def test_the_faults_are_read_from_their_pack_not_the_overlays_folder(self):
        self.assertEqual(catalog.overlay_file(catalog.FAULT_LINES), catalog.FAULTS_FILE)
        self.assertEqual(catalog.FAULTS_FILE, catalog.PACKS_FOLDER / "faults" / catalog.FAULT_LINES)
        self.assertEqual(catalog.overlay_file(catalog.TRANSPORT_LINES), catalog.OVERLAYS_FOLDER / catalog.TRANSPORT_LINES)
        self.assertNotIn(catalog.FAULT_LINES, catalog.carried_overlay_files())
        self.assertIn(catalog.TRANSPORT_LINES, catalog.carried_overlay_files())

    def test_the_faults_are_credited_with_the_edition_added(self):
        from unittest import mock
        with mock.patch.object(catalog.packs, "source_line", return_value="活動斷層：（2021 年版）") as line:
            self.assertEqual(catalog.OVERLAY_OF["fault"].source, "活動斷層：（2021 年版）")
            self.assertEqual(catalog.source_faults(), "活動斷層：（2021 年版）")
        self.assertEqual(line.call_args.args[1], "faults")
        self.assertEqual(catalog.OVERLAY_OF["highway"].source, catalog.SOURCE_TRANSPORT)
        recipe = {"base": "taiwan", "counties": {"fill": "plain", "level": "county"}, "contours": {"show": False}, "rivers": {"show": False},
                  "data": {"source": "density", "credit": ""}, "overlays": ["highway"]}
        self.assertFalse(any("活動斷層" in line for line in layout.sources_of(recipe)))    # credited only when drawn
        self.assertIn(catalog.source_faults(), layout.sources_of({**recipe, "overlays": ["fault"]}))

    def test_a_dashed_legend_row_is_drawn_as_dashes(self):
        paper = sheet.Sheet("Noto Sans TC", 210, 297)
        before = len(paper.commands)
        paper.dashes(sheet.Rect(0, 0, 8, 1), "#000000", 1.0, [4, 3])
        self.assertGreater(len(paper.commands) - before, 2)


class EarthquakeTest(unittest.TestCase):
    def test_epicentres_are_not_cut_to_the_land_and_each_band_has_its_size_and_row(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock
        self.assertEqual(catalog.drawn_overlays(["earthquake"]), ["earthquake", "quake_m6", "quake_m7"])
        with tempfile.TemporaryDirectory() as folder:
            whole = Path(folder) / catalog.EARTHQUAKES
            whole.write_text(json.dumps({"type": "FeatureCollection", "features": [
                {"type": "Feature", "properties": {"KIND": "earthquake"}, "geometry": {"type": "Point", "coordinates": [122.5, 24.0]}}]}))
            job = layout.Job()
            recipe = {"colour": "colour", "font": "Noto Sans TC", "overlays": ["earthquake"], "layers": ["counties", "earthquake"]}
            with mock.patch.object(catalog, "OVERLAYS_FOLDER", Path(folder)), \
                    mock.patch.object(translate.prepare, "clipped_overlay", side_effect=AssertionError("cut")):
                rows, layers = translate.add_overlays(job, recipe, Path(folder) / "area.geojson", layout.COLOURS["colour"])
        self.assertEqual(job.data, [whole])
        self.assertEqual([row[-1] for row in rows], ["地震震央，規模 5–5.9", "規模 6–6.9", "規模 7 以上"])
        self.assertIn('"size": 9', " ".join(job.commands))


class FactoryTest(unittest.TestCase):
    COUNTS = {"industries": {"29": "機械設備製造業"}, "towns": {"臺北市中正區": {"total": 3, "29": 2}}, "counties": {"臺北市": {"total": 9}}}

    def test_the_counts_of_the_industry_asked_for_and_none_where_there_are_none(self):
        from unittest import mock
        recipe = {"colour": "colour", "counties": {**ClassesTest.PALETTE, "level": "town"},
                  "data": {"source": "factories", "industry": "29", "values": {}, "title": "", "credit": "", "method": "manual",
                           "classes": 3, "breaks": [1, 2]}}
        drawn = [{"properties": {"NAME": "臺北市中正區"}}, {"properties": {"NAME": "臺北市大安區"}}]
        with mock.patch.object(catalog, "factories", return_value=self.COUNTS):
            found = translate.classes_of(recipe, None, drawn)
            self.assertEqual(found.title, "機械設備製造業工廠家數（家）")
            self.assertEqual(found.members, (("臺北市大安區",), (), ("臺北市中正區",)))
            county = {**recipe, "counties": {**recipe["counties"], "level": "county"}, "data": {**recipe["data"], "industry": ""}}
            self.assertEqual(translate.classes_of(county, None, [{"properties": {"COUNTYNAME": "臺北市"}}]).title, "登記工廠家數（家）")


class CanvasSourcesTest(unittest.TestCase):
    """A map shown on the canvas credits its data as the printed sheet does: its sources go with the drawing."""

    def test_the_canvas_meta_carries_the_sheets_sources(self):
        from geomaps import layout
        cat = catalog.load()
        given = recipe.normalize({"years": "minguo"}, cat)
        job = translate.build(given, cat, Path("out.png"), 80, canvas=(200, 150))
        self.assertEqual(job.meta["sources"], layout.SOURCES_LEAD + "　".join(layout.sources_of(given)))
        self.assertIn("data.gov.tw/license", job.meta["sources"])
        self.assertIn("民國 114 年", job.meta["sources"], "in the years the map asks for")


class ReliefCommandsTest(unittest.TestCase):
    """The light, strength and stretch of the shading reach the engine as the recipe says."""

    def commands(self, **relief_settings):
        r = recipe.normalize({"relief": {"show": True, **relief_settings}}, catalog.load())
        job = layout.Job(data=[], commands=[])
        with mock.patch.object(translate.prepare, "relief_window", return_value=Path("/tmp/relief_x.tif")) as window:
            translate.add_relief(job, r, Path("/tmp/area.geojson"), [120.6, 24.25, 121.3, 24.75], 160.0)
        symbology = next(c for c in job.commands if '"shadedRelief"' in c)
        return job, symbology, window

    def test_the_default_is_lit_from_the_north_west_at_45_degrees_stretched_twice(self):
        job, symbology, _ = self.commands()
        for part in ('"azimuth": 315', '"altitude": 45', '"zFactor": 2'):
            self.assertIn(part, symbology)
        self.assertEqual(set(job.meta["relief"]["choices"]), {"auto", "fast", "fine"})

    def test_the_settings_change_the_light(self):
        _, symbology, _ = self.commands(light="ne", strength="strong", exaggeration=5)
        for part in ('"azimuth": 45', '"altitude": 35', '"zFactor": 5'):
            self.assertIn(part, symbology)

    def test_the_detail_picks_how_fine_the_window_is_cut(self):
        _, _, auto = self.commands()
        _, _, fine = self.commands(detail="fine")
        self.assertGreater(auto.call_args.args[2], fine.call_args.args[2])
