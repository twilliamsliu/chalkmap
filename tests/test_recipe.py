import unittest

from geomaps import catalog, recipe


class FakeCatalog:
    """Three counties, enough to exercise selection without reading the 13 MB boundary file."""
    counties = ["臺北市", "高雄市", "金門縣"]
    towns = ["臺北市中正區", "高雄市旗津區"]
    _bounds = {("臺北市", catalog.MAIN_ISLAND): [121.4, 24.9, 121.7, 25.2],
               ("高雄市", catalog.MAIN_ISLAND): [120.1, 22.4, 121.1, 23.5],
               ("高雄市", "東沙群島"): [116.7, 20.6, 116.8, 20.8],
               ("金門縣", "金門"): [118.1, 24.1, 118.5, 24.6]}

    def extent(self, counties, regions):
        found = [b for (c, r), b in self._bounds.items() if c in counties and r in regions]
        return catalog.union(found) if found else None


CAT = FakeCatalog()


class NormalizeTest(unittest.TestCase):
    def test_empty_recipe_gets_every_default(self):
        r = recipe.normalize({}, CAT)
        self.assertEqual(r["area"]["counties"], CAT.counties)
        self.assertEqual(r["page"], {"size": "a4", "orientation": "portrait", "width": 210, "height": 297})
        self.assertIsNone(r["view"])

    def test_normalizing_twice_changes_nothing(self):
        once = recipe.normalize({"title": "  圖（一） "}, CAT)
        self.assertEqual(recipe.normalize(once, CAT), once)
        self.assertEqual(once["title"], "圖（一）")

    def test_landscape_swaps_the_page_sides(self):
        r = recipe.normalize({"page": {"orientation": "landscape"}}, CAT)
        self.assertEqual((r["page"]["width"], r["page"]["height"]), (297, 210))

    def test_custom_page_keeps_its_size_and_is_bounded(self):
        r = recipe.normalize({"page": {"size": "custom", "width": 150, "height": 150}}, CAT)
        self.assertEqual((r["page"]["width"], r["page"]["height"]), (150, 150))
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"page": {"size": "custom", "width": 5, "height": 150}}, CAT)

    def test_unknown_county_is_refused(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"area": {"counties": ["不存在縣"]}}, CAT)

    def test_counties_come_back_in_catalogue_order(self):
        r = recipe.normalize({"area": {"counties": ["高雄市", "臺北市", "高雄市"]}}, CAT)
        self.assertEqual(r["area"]["counties"], ["臺北市", "高雄市"])

    def test_area_with_nothing_to_draw_is_refused(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"area": {"counties": ["金門縣"], "regions": [catalog.MAIN_ISLAND]}}, CAT)

    def test_inset_is_dropped_when_no_selected_county_reaches_it(self):
        r = recipe.normalize({"area": {"counties": ["臺北市"], "insets": ["東沙群島", "金門"]}}, CAT)
        self.assertEqual(r["area"]["insets"], [])

    def test_inset_is_dropped_when_the_region_is_already_on_the_main_map(self):
        r = recipe.normalize({"area": {"regions": [catalog.MAIN_ISLAND, "金門"], "insets": ["金門", "東沙群島"]}}, CAT)
        self.assertEqual(r["area"]["insets"], ["東沙群島"])

    def test_highlight_must_be_among_the_drawn_counties(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"area": {"counties": ["臺北市"]}, "counties": {"highlight": ["高雄市"]}}, CAT)

    def test_grey_range_must_run_light_to_dark(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"counties": {"grey": [80, 20]}}, CAT)

    def test_view_is_checked(self):
        r = recipe.normalize({"view": {"center": [121.5, 25.0], "scale": 123456.7}}, CAT)
        self.assertEqual(r["view"], {"center": [121.5, 25.0], "scale": 123457})
        for bad in ({"center": [10, 25], "scale": 1000}, {"center": [121, 25], "scale": 5}, {"center": "x"}, "oops"):
            with self.assertRaises(recipe.RecipeError):
                recipe.normalize({"view": bad}, CAT)

    def test_unknown_keys_are_ignored_and_bad_choices_refused(self):
        self.assertNotIn("evil", recipe.normalize({"evil": 1, "show": {"evil": True}}, CAT))
        for bad in ({"font": "Comic Sans"}, {"colour": "neon"}, {"contours": {"interval": 7}}, {"version": 9}, []):
            with self.assertRaises(recipe.RecipeError):
                recipe.normalize(bad, CAT)

    def test_a_section_of_the_wrong_type_is_refused_not_crashed_on(self):
        for bad in ({"area": []}, {"page": "x"}, {"show": 1}, {"counties": None}, {"rivers": []}, {"contours": 5},
                    {"rivers": {"names": "淡水河"}}):
            with self.assertRaises(recipe.RecipeError):
                recipe.normalize(bad, CAT)

    def test_page_too_small_for_a_map_is_refused(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"page": {"size": "custom", "width": 60, "height": 62}}, CAT)
        bare = {"page": {"size": "custom", "width": 60, "height": 62}, "show": {"title": False, "subtitle": False, "sources": False}}
        made = recipe.normalize(bare, CAT)
        self.assertEqual((made["page"]["width"], made["show"]["sources"]), (60, True))       # room is counted for the sources, which cannot be switched off
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({**bare, "page": {"size": "custom", "width": 60, "height": 61}}, CAT)

    def test_page_too_short_for_the_inset_maps_is_refused(self):
        # The square inset frames are sized to fit four down the map's right edge: on a short sheet that came to a negative side.
        short = {"page": {"size": "custom", "width": 120, "height": 90}}
        recipe.normalize(short, CAT)                                    # without insets the sheet will do
        with self.assertRaises(recipe.RecipeError) as caught:
            recipe.normalize({**short, "area": {"insets": ["金門"]}}, CAT)
        self.assertIn("附圖", str(caught.exception))
        a5 = recipe.normalize({"page": {"size": "a5", "orientation": "landscape"}, "area": {"insets": ["金門"]}}, CAT)
        self.assertEqual(a5["area"]["insets"], ["金門"])          # the smallest printed sheet still takes them

    def test_page_too_large_to_draw_is_refused(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"page": {"size": "custom", "width": 800, "height": 800}}, CAT)

    def test_text_loses_what_cannot_be_drawn_or_passed_to_the_engine(self):
        r = recipe.normalize({"title": "圖\ud800（一）\x00\n", "rivers": {"names": ["淡水河", "", 5, " 基隆河 "]}}, CAT)
        self.assertEqual(r["title"], "圖（一）")
        self.assertEqual(r["rivers"]["names"], ["淡水河", "基隆河"])

    def test_world_section(self):
        r = recipe.normalize({"base": "world", "world": {"continents": ["非洲", "亞洲"], "highlight": ["TWN"]}}, CAT, ["JPN", "TWN"])
        self.assertEqual(r["base"], "world")
        self.assertEqual(r["world"]["continents"], ["亞洲", "非洲"])
        self.assertEqual(r["world"]["highlight"], ["TWN"])
        self.assertEqual(len(recipe.normalize({"base": "world"}, CAT)["world"]["continents"]), len(catalog.CONTINENTS))
        for bad in ({"base": "moon"}, {"world": {"projection": "flat"}}, {"world": {"continents": ["亞特蘭提斯"]}},
                    {"world": {"highlight": ["XXX"]}}, {"world": 3}):
            with self.assertRaises(recipe.RecipeError):
                recipe.normalize(bad, CAT, ["JPN", "TWN"])

    def test_a_world_view_may_be_anywhere_and_wraps_past_the_date_line(self):
        r = recipe.normalize({"base": "world", "view": {"center": [200, -40], "scale": 150_000_000}}, CAT)
        self.assertEqual(r["view"], {"center": [-160, -40], "scale": 150_000_000})
        self.assertEqual(recipe.normalize({"base": "world", "view": {"center": [0, 10], "scale": 5_000_000}}, CAT)["view"]["center"], [0, 10])
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"base": "world", "view": {"center": [0, 95], "scale": 5_000_000}}, CAT)

    def test_a_taiwan_view_stays_near_taiwan(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"view": {"center": [0, 10], "scale": 5_000_000}}, CAT)

    def test_text_is_trimmed_to_a_limit(self):
        self.assertEqual(len(recipe.normalize({"title": "字" * 999}, CAT)["title"]), recipe.TEXT_MAX)


class LegendTest(unittest.TestCase):
    def test_an_older_recipe_gets_the_legend_where_it_always_was(self):
        self.assertEqual(recipe.normalize({}, CAT)["legend"], {"position": "bottom-left", "layout": "vertical", "columns": 1, "note": "", "omit": []})

    def test_a_corner_and_a_layout_are_kept(self):
        given = {"legend": {"position": "top-right", "layout": "horizontal"}}
        self.assertEqual(recipe.normalize(given, CAT)["legend"], {**given["legend"], "columns": 1, "note": "", "omit": []})

    def test_an_unknown_corner_is_refused(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"legend": {"position": "middle"}}, CAT)


class CustomPaletteTest(unittest.TestCase):
    COLOURS = ["#FFFFFF", "#ccddee", "#8899aa", "#445566", "#000000"]

    def test_an_older_recipe_gets_a_custom_palette_to_start_from(self):
        self.assertEqual(recipe.normalize({}, CAT)["counties"]["custom"], catalog.PALETTES["橘紅"])

    def test_own_colours_are_kept_in_lower_case(self):
        r = recipe.normalize({"counties": {"palette": catalog.CUSTOM_PALETTE, "custom": self.COLOURS}}, CAT)
        self.assertEqual(r["counties"]["palette"], catalog.CUSTOM_PALETTE)
        self.assertEqual(r["counties"]["custom"], [c.lower() for c in self.COLOURS])

    def test_bad_colours_do_not_stop_a_map_that_uses_another_palette(self):
        r = recipe.normalize({"counties": {"palette": "藍", "custom": ["#ffffff"]}}, CAT)
        self.assertEqual(r["counties"]["custom"], catalog.PALETTES["橘紅"])

    def test_anything_but_five_plain_colours_is_refused(self):
        bad = [self.COLOURS[:4], [*self.COLOURS, "#123456"], [*self.COLOURS[:4], "red"], [*self.COLOURS[:4], "#12345"],
               [*self.COLOURS[:4], "#123456ff"], [*self.COLOURS[:4], '#12345"'], [*self.COLOURS[:4], 5], "#ffffff", None]
        for custom in bad:
            with self.assertRaises(recipe.RecipeError, msg=repr(custom)):
                recipe.normalize({"counties": {"palette": catalog.CUSTOM_PALETTE, "custom": custom}}, CAT)


class FurnitureTest(unittest.TestCase):
    def test_an_older_recipe_gets_the_arrow_bar_and_borders_as_they_were(self):
        r = recipe.normalize({}, CAT)
        self.assertEqual((r["northArrow"]["position"], r["northArrow"]["style"], r["northArrow"]["size"]), ("top-right", "classic", "medium"))
        self.assertEqual((r["scaleBar"]["position"], r["scaleBar"]["units"], r["scaleBar"]["divisions"]), ("bottom-right", "auto", 0))
        self.assertEqual((r["counties"]["borderWidth"], r["world"]["borderWidth"]), (0.6, 0.4))

    def test_choices_are_kept(self):
        given = {"northArrow": {"position": "bottom-left", "style": "star", "size": "large", "colour": "#AA0000"},
                 "scaleBar": {"position": "top-left", "style": "line", "size": "small", "units": "miles", "divisions": 5, "colour": "#004488"},
                 "counties": {"borderWidth": 1.5}}
        r = recipe.normalize(given, CAT)
        self.assertEqual(r["northArrow"], {**given["northArrow"], "colour": "#aa0000"})
        self.assertEqual(r["scaleBar"], given["scaleBar"])
        self.assertEqual(r["counties"]["borderWidth"], 1.5)

    def test_what_is_not_offered_is_refused(self):
        bad = [{"northArrow": {"style": "rocket"}}, {"northArrow": {"size": "huge"}}, {"northArrow": {"colour": "red"}},
               {"northArrow": {"position": "middle"}}, {"scaleBar": {"units": "furlongs"}}, {"scaleBar": {"divisions": 99}},
               {"scaleBar": {"divisions": True}}, {"scaleBar": {"colour": ["#000000"]}}, {"counties": {"borderWidth": 0}},
               {"counties": {"borderWidth": 50}}, {"counties": {"borderWidth": "thick"}}, {"world": {"borderWidth": -1}}]
        for given in bad:
            with self.assertRaises(recipe.RecipeError, msg=repr(given)):
                recipe.normalize(given, CAT)


class DataTest(unittest.TestCase):
    def test_an_older_recipe_is_coloured_by_density_with_the_breaks_it_always_had(self):
        data = recipe.normalize({}, CAT)["data"]
        self.assertEqual((data["source"], data["method"], data["classes"], data["breaks"], data["values"]),
                         ("density", "manual", 5, catalog.DENSITY_BREAKS, {}))

    def test_figures_are_kept_for_every_county_there_is_and_no_other(self):
        given = {"data": {"source": "custom", "values": {"臺北市": 12, "金門縣": 3.5, "火星縣": 9}}, "area": {"counties": ["臺北市"]}}
        self.assertEqual(recipe.normalize(given, CAT)["data"]["values"], {"臺北市": 12, "金門縣": 3.5})

    def test_manual_breaks_decide_the_number_of_classes(self):
        data = recipe.normalize({"data": {"method": "manual", "classes": 7, "breaks": [10, 20]}}, CAT)["data"]
        self.assertEqual((data["classes"], data["breaks"]), (3, [10, 20]))

    def test_another_method_keeps_the_number_of_classes_asked_for(self):
        data = recipe.normalize({"data": {"method": "natural", "classes": 6}}, CAT)["data"]
        self.assertEqual((data["method"], data["classes"]), ("natural", 6))

    def test_a_number_too_large_to_handle_is_refused_like_any_other(self):
        for data in ({"values": {"臺北市": 10 ** 400}}, {"breaks": [10 ** 400]}, {"values": {"臺北市": -(10 ** 400)}}):
            with self.assertRaises(recipe.RecipeError, msg=repr(data)[:40]):
                recipe.normalize({"data": data}, CAT)

    def test_what_makes_no_sense_is_refused(self):
        bad = [{"values": []}, {"values": {"臺北市": "多"}}, {"values": {"臺北市": float("nan")}}, {"values": {"臺北市": float("inf")}},
               {"values": {"臺北市": True}}, {"values": {"臺北市": 1e30}}, {"breaks": []}, {"breaks": [5, 5]}, {"breaks": [9, 3]},
               {"breaks": [1, 2, 3, 4, 5, 6, 7]}, {"breaks": ["1"]}, {"breaks": [float("nan")]}, {"method": "magic"},
               {"method": "equal", "classes": 1}, {"method": "equal", "classes": 8}, {"method": "equal", "classes": 2.5},
               {"source": "moon"}]
        for data in bad:
            with self.assertRaises(recipe.RecipeError, msg=repr(data)):
                recipe.normalize({"data": data}, CAT)


if __name__ == "__main__":
    unittest.main()


class LevelTest(unittest.TestCase):
    """A map of Taiwan by counties or by townships, coloured by figures that come with the program or the user's."""

    def test_counties_by_default(self):
        self.assertEqual(recipe.normalize({}, CAT)["counties"]["level"], "county")

    def test_townships_and_the_figures_that_come_with_the_program(self):
        for source in catalog.FIGURES:
            r = recipe.normalize({"counties": {"level": "town"}, "data": {"source": source}}, CAT)
            self.assertEqual((r["counties"]["level"], r["data"]["source"]), ("town", source))
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"counties": {"level": "village"}}, CAT)
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"data": {"source": "income"}}, CAT)

    def test_townships_are_not_numbered(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"counties": {"level": "town", "labels": "number"}}, CAT)

    def test_figures_for_counties_and_townships_are_kept_together_and_others_left_out(self):
        values = {"臺北市": 1, "臺北市中正區": 2, "東京都": 3}
        r = recipe.normalize({"counties": {"level": "town"}, "data": {"source": "custom", "values": values}}, CAT)
        self.assertEqual(r["data"]["values"], {"臺北市": 1, "臺北市中正區": 2})


class OverlaysTest(unittest.TestCase):
    def test_overlays_are_kept_in_the_catalogues_order_and_unknown_ones_refused(self):
        r = recipe.normalize({"overlays": ["metro", "highway", "metro"]}, CAT)
        self.assertEqual(r["overlays"], ["highway", "metro"])
        self.assertEqual(recipe.normalize({}, CAT)["overlays"], [])
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"overlays": ["ferry"]}, CAT)


class ReliefTest(unittest.TestCase):
    DEFAULT = {"show": False, "light": "nw", "strength": "normal", "exaggeration": 2, "detail": "auto"}

    def test_relief_is_off_by_default_lit_from_the_north_west(self):
        self.assertEqual(recipe.normalize({}, CAT)["relief"], self.DEFAULT)
        self.assertTrue(recipe.normalize({"relief": {"show": 1}}, CAT)["relief"]["show"])

    def test_a_map_from_before_the_settings_is_drawn_as_it_was(self):
        self.assertEqual(recipe.normalize({"relief": {"show": True}}, CAT)["relief"], {**self.DEFAULT, "show": True})

    def test_the_settings_take_only_their_choices(self):
        given = {"show": True, "light": "ne", "strength": "strong", "exaggeration": 5, "detail": "fine"}
        self.assertEqual(recipe.normalize({"relief": given}, CAT)["relief"], given)
        for bad in ({"light": "se"}, {"strength": "max"}, {"exaggeration": 4}, {"exaggeration": 2.0}, {"detail": "best"}):
            with self.assertRaises(recipe.RecipeError):
                recipe.normalize({"relief": bad}, CAT)


class LayersTest(unittest.TestCase):
    """The map's layers, listed bottom to top: what is drawn follows from the list and what is hidden."""

    def test_a_recipe_from_before_the_list_has_it_made_from_what_it_shows(self):
        r = recipe.normalize({"contours": {"show": True}, "rivers": {"show": True}, "overlays": ["highway"]}, CAT)
        self.assertEqual(r["layers"], ["counties", "contours", "rivers", "highway"])
        self.assertEqual((r["hidden"], r["counties"]["show"]), ([], True))

    def test_the_list_decides_what_is_drawn_and_hidden_ones_are_not(self):
        r = recipe.normalize({"layers": ["counties", "rivers", "relief", "metro"], "hidden": ["rivers", "nowhere"],
                              "contours": {"show": True}}, CAT)
        self.assertEqual(r["layers"], ["counties", "rivers", "relief", "metro"])
        self.assertEqual(r["hidden"], ["rivers"])
        self.assertEqual([r[s]["show"] for s in ("rivers", "relief", "contours")], [False, True, False])
        self.assertEqual(r["overlays"], ["metro"])

    def test_the_base_layer_is_always_listed_and_may_be_hidden(self):
        r = recipe.normalize({"layers": ["rivers"], "hidden": ["counties"]}, CAT)
        self.assertEqual(r["layers"][0], "counties")
        self.assertFalse(r["counties"]["show"])

    def test_an_unknown_layer_is_refused(self):
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"layers": ["counties", "ferry"]}, CAT)
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"layers": ["counties", "file:a1"]}, CAT)      # no such file

    def test_the_users_own_layer_is_kept_and_listed(self):
        point = {"type": "Feature", "properties": {"名稱": "學校"}, "geometry": {"type": "Point", "coordinates": [121.5, 25.0]}}
        layer = {"id": "a1", "name": "學校", "shape": "point", "geojson": {"type": "FeatureCollection", "features": [point]},
                 "fields": ["名稱"], "labels": "名稱"}
        r = recipe.normalize({"files": [layer], "layers": ["counties", "file:a1"]}, CAT)
        self.assertEqual(r["files"][0]["labels"], "名稱")
        self.assertEqual(r["layers"], ["counties", "file:a1"])
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"files": [{**layer, "shape": "line"}]}, CAT)


class FormatAndLegendWordsTest(unittest.TestCase):
    def test_an_older_map_writes_its_figures_as_before(self):
        data = recipe.normalize({}, CAT)["data"]
        self.assertEqual(data["format"], {"decimals": -1, "grouping": True, "scale": "", "unit": ""})
        self.assertEqual(data["labels"], [])

    def test_a_format_given_in_part_keeps_the_rest(self):
        data = recipe.normalize({"data": {"format": {"scale": "萬", "unit": "人"}}}, CAT)["data"]
        self.assertEqual(data["format"], {"decimals": -1, "grouping": True, "scale": "萬", "unit": "人"})

    def test_a_wrong_format_is_refused(self):
        for fmt in ({"scale": "千"}, {"decimals": 7}, {"decimals": True}, {"decimals": 1.0}, {"unit": "很長很長很長的單位名稱"}, "萬"):
            with self.subTest(fmt=fmt), self.assertRaises(recipe.RecipeError):
                recipe.normalize({"data": {"format": fmt}}, CAT)

    def test_class_words_are_text_and_no_more_than_the_classes_can_be(self):
        self.assertEqual(recipe.normalize({"data": {"labels": ["稀疏", "", " 稠密 "]}}, CAT)["data"]["labels"], ["稀疏", "", "稠密"])
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"data": {"labels": ["a"] * 20}}, CAT)

    def test_legend_columns_note_and_layers_left_out(self):
        legend = recipe.normalize({"legend": {"columns": 2, "note": "  人口以戶籍為準 ", "omit": ["rivers", "rivers"]}}, CAT)["legend"]
        self.assertEqual((legend["columns"], legend["note"], legend["omit"]), (2, "人口以戶籍為準", ["rivers"]))
        for columns in (5, True, 2.0, "2"):
            with self.subTest(columns=columns), self.assertRaises(recipe.RecipeError):
                recipe.normalize({"legend": {"columns": columns}}, CAT)

    def test_a_template_label_needs_words(self):
        counties = recipe.normalize({"counties": {"labels": "template", "template": "{名稱}：{數值}"}}, CAT)["counties"]
        self.assertEqual(counties["template"], "{名稱}：{數值}")
        with self.assertRaises(recipe.RecipeError):
            recipe.normalize({"counties": {"labels": "template", "template": "  "}}, CAT)


class StopsTest(unittest.TestCase):
    """The lesson's stops: views kept in the recipe, never drawn."""

    def test_stops_are_kept_named_and_rounded(self):
        cat = catalog.load()
        r = recipe.normalize({"stops": [{"name": " 濁水溪 ", "center": [120.5, 23.8], "scale": 300000.4, "width": 186, "height": 244}]}, cat)
        self.assertEqual(r["stops"], [{"name": "濁水溪", "center": [120.5, 23.8], "scale": 300000, "width": 186, "height": 244}])
        self.assertEqual(recipe.normalize({}, cat)["stops"], [])

    def test_what_is_not_a_stop_is_refused(self):
        cat = catalog.load()
        good = {"name": "", "center": [120.5, 23.8], "scale": 300000, "width": 186, "height": 244}
        for wrong in ("x", [1], [good] * (recipe.STOPS_MAX + 1), [{**good, "center": [0, 0]}], [{**good, "scale": True}],
                      [{**good, "width": "a"}], [{**good, "height": 5}], [{**good, "name": 3}]):
            with self.assertRaises(recipe.RecipeError, msg=str(wrong)[:60]):
                recipe.normalize({"stops": wrong}, cat)
