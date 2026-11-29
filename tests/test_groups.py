"""Regions coloured by hand: groups of counties or countries, each a colour, listed in the legend."""
import json
import unittest
from pathlib import Path

from geomaps import catalog, groups, layout, recipe, translate
from geomaps.recipe import RecipeError

NORTH = {"name": "北部", "colour": "#8ECAE6", "members": ["新北市", "臺北市"]}
CENTRE = {"name": "中部", "colour": "#a7c957", "members": ["臺中市"]}


def commands(job) -> list:
    out = []
    for at in range(0, len(job.commands), 2):
        name, _, params = job.commands[at + 1].partition("=")
        out.append((name, json.loads(params) if params else {}))
    return out


class NormalizeTest(unittest.TestCase):
    KNOWN = ["臺北市", "新北市", "臺中市", "高雄市"]

    def test_groups_keep_their_names_colours_and_members_in_the_maps_order(self):
        found = groups.normalize([NORTH, CENTRE], self.KNOWN, self.KNOWN, "分組")
        self.assertEqual(found, [{"name": "北部", "colour": "#8ecae6", "members": ["臺北市", "新北市"]},
                                 {"name": "中部", "colour": "#a7c957", "members": ["臺中市"]}])

    def test_a_member_is_in_one_group_only_the_first(self):
        found = groups.normalize([NORTH, {**CENTRE, "members": ["臺北市", "臺中市"]}], self.KNOWN, self.KNOWN, "分組")
        self.assertEqual(found[1]["members"], ["臺中市"])

    def test_members_off_the_map_are_let_go_and_unknown_ones_refused(self):
        found = groups.normalize([NORTH], self.KNOWN, ["臺北市", "臺中市"], "分組")
        self.assertEqual(found[0]["members"], ["臺北市"])
        with self.assertRaises(groups.GroupError):
            groups.normalize([{**NORTH, "members": ["火星市"]}], self.KNOWN, self.KNOWN, "分組")

    def test_what_is_not_a_group_is_refused(self):
        wrong = [[NORTH] * (groups.GROUPS_MAX + 1), "北部", [1], [{**NORTH, "colour": "red"}], [{**NORTH, "colour": "#ffffff;x"}],
                 [{**NORTH, "name": 3}], [{**NORTH, "members": "臺北市"}], [{**NORTH, "members": [1]}]]
        for value in wrong:
            with self.assertRaises(groups.GroupError, msg=str(value)[:60]):
                groups.normalize(value, self.KNOWN, self.KNOWN, "分組")

    def test_a_group_with_more_members_than_there_are_names_is_refused(self):
        with self.assertRaises(groups.GroupError):
            groups.normalize([{**NORTH, "members": ["臺北市"] * 5}], self.KNOWN, self.KNOWN, "分組")

    def test_names_are_trimmed_and_cut_short(self):
        found = groups.normalize([{**NORTH, "name": "  北\u0000部" + "長" * 40}], self.KNOWN, self.KNOWN, "分組")
        self.assertEqual(len(found[0]["name"]), groups.NAME_MAX)
        self.assertTrue(found[0]["name"].startswith("北部"))

    def test_black_and_white_gives_greys_light_to_dark(self):
        greys = groups.shades([NORTH, CENTRE, NORTH], [10, 70])
        self.assertEqual(greys[0], "#e6e6e6")
        self.assertEqual(greys, sorted(greys, reverse=True))
        self.assertEqual(groups.shades([NORTH], None), ["#8ECAE6"])


class RecipeTest(unittest.TestCase):
    def test_a_taiwan_recipe_keeps_its_groups_within_its_area(self):
        cat = catalog.load()
        r = recipe.normalize({"area": {"counties": ["臺北市", "臺中市"]}, "counties": {"fill": "groups", "groups": [NORTH, CENTRE]}}, cat)
        self.assertEqual(r["counties"]["fill"], "groups")
        self.assertEqual([g["members"] for g in r["counties"]["groups"]], [["臺北市"], ["臺中市"]])
        with self.assertRaises(RecipeError):
            recipe.normalize({"counties": {"groups": [{**NORTH, "members": ["東京都"]}]}}, cat)

    def test_a_world_recipe_takes_country_codes(self):
        cat, codes = catalog.load(), ["THA", "VNM", "FRA"]
        r = recipe.normalize({"base": "world", "world": {"fill": "groups", "groups": [{"name": "東協", "colour": "#f4a261", "members": ["VNM", "THA"]}]}},
                             cat, codes)
        self.assertEqual(r["world"]["groups"][0]["members"], ["THA", "VNM"])
        with self.assertRaises(RecipeError):
            recipe.normalize({"base": "world", "world": {"groups": [{"name": "x", "colour": "#000000", "members": ["XXX"]}]}}, cat, codes)


class DrawTest(unittest.TestCase):
    def _taiwan(self, **counties):
        cat = catalog.load()
        r = recipe.normalize({"counties": {"fill": "groups", "groups": [NORTH, CENTRE, {"name": "空", "colour": "#000000", "members": []}], **counties}}, cat)
        return translate.build(r, cat, Path("out.png"), 80)

    def test_each_group_with_members_is_a_layer_in_its_colour_and_a_row_of_the_legend(self):
        found = commands(self._taiwan())
        exports = [p for n, p in found if n == "gp.run" and p["params"].get("output", "").startswith(groups.LAYER)]
        self.assertEqual([e["params"]["output"] for e in exports], ["group_0", "group_1"])        # the empty group draws nothing
        self.assertIn("'臺北市', '新北市'", exports[0]["params"]["where"])
        colours = {p["layer"]: p["color"] for n, p in found if n == "layer.color"}
        self.assertEqual((colours["group_0"], colours["group_1"]), ("#8ecae6ff", "#a7c957ff"))
        priorities = {p["layer"]: p["value"] for n, p in found if n == "layer.priority"}
        self.assertLess(priorities["group_1"], priorities[translate.COUNTIES])                  # under the borders

    def test_the_legend_lists_the_groups_unless_left_out(self):
        cat = catalog.load()
        given = {"counties": {"fill": "groups", "groups": [NORTH, CENTRE]}, "legend": {"omit": []}}
        job = translate.build(recipe.normalize(given, cat), cat, Path("out.png"), 80)
        self.assertIn("legend", [e["key"] for e in job.meta["elements"]])
        omitted = translate.build(recipe.normalize({**given, "legend": {"omit": ["counties"]}}, cat), cat, Path("out.png"), 80)
        self.assertNotIn("legend", [e["key"] for e in omitted.meta["elements"]])

    def test_a_map_by_township_colours_them_by_their_county(self):
        found = commands(self._taiwan(level="town"))
        export = next(p for n, p in found if n == "gp.run" and p["params"].get("output") == "group_0")
        self.assertEqual(export["params"]["input"], translate.TOWNS)
        self.assertTrue(export["params"]["where"].startswith("COUNTYNAME IN"))

    def test_black_and_white_draws_the_groups_in_greys(self):
        cat = catalog.load()
        r = recipe.normalize({"colour": "grey", "counties": {"fill": "groups", "groups": [NORTH, CENTRE], "grey": [0, 70]}}, cat)
        colours = {p["layer"]: p["color"] for n, p in commands(translate.build(r, cat, Path("out.png"), 80)) if n == "layer.color"}
        self.assertEqual(colours["group_0"], groups.shades([NORTH, CENTRE], groups.GREYS)[0] + "ff")     # dark enough to show on white
        self.assertLessEqual(int(colours["group_0"][1:3], 16), 255 * 0.8)

    def test_a_world_groups_countries_off_the_map_have_no_row_in_the_legend(self):
        cat = catalog.load()
        r = recipe.normalize({"base": "world", "world": {"fill": "groups", "continents": ["歐洲"],
                                                           "groups": [{"name": "東協", "colour": "#f4a261", "members": ["THA"]}]}},
                             cat, catalog.load_world().codes)
        job = translate.build(r, cat, Path("out.png"), 80)
        self.assertNotIn("group_0", [p.get("layer") for n, p in commands(job)])
        self.assertNotIn("legend", [e["key"] for e in job.meta["elements"]])

    def test_a_world_map_draws_its_groups_over_the_countries_with_their_borders(self):
        cat = catalog.load()
        r = recipe.normalize({"base": "world", "world": {"fill": "groups", "groups": [{"name": "東協", "colour": "#f4a261", "members": ["THA"]}]}},
                             cat, catalog.load_world().codes)
        found = commands(translate.build(r, cat, Path("out.png"), 80))
        outline = next(p for n, p in found if n == "layer.outline" and p["layer"] == "group_0")
        self.assertEqual(outline["width"], r["world"]["borderWidth"])
        priorities = {p["layer"]: p["value"] for n, p in found if n == "layer.priority"}
        self.assertGreater(priorities["group_0"], priorities["countries"])


if __name__ == "__main__":
    unittest.main()
