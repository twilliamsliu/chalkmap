"""translate.build_taiwan and translate_world.build: which layers a map has, how they stack, what the editor is told.

The cutting of data (geomaps.prepare, which runs the engine) is stood in for: these tests are about what the
translation decides, not about the files. They need the workspace's catalogue (counties; the world for the world).
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from geomaps import catalog, prepare, recipe, translate, translate_world

NAMED_POINT = {"type": "Feature", "properties": {"LABEL": "x"}, "geometry": {"type": "Point", "coordinates": [121, 24]}}


def calls(job, name: str) -> list:
    """The parameters of every `name` command in the job, in order."""
    found = []
    for flag, text in zip(job.commands[::2], job.commands[1::2]):
        command, _, params = text.partition("=")
        if flag == "--cmd" and command == name:
            found.append(json.loads(params) if params else None)
    return found


def stack(job) -> list:
    """The layers by priority, from the bottom up."""
    return [p["layer"] for p in sorted(calls(job, "layer.priority"), key=lambda p: p["value"])]


def texts(job) -> list:
    return [e["text"] for e in calls(job, "layout.addElement") if e.get("kind") == "text"]


class Fakes:
    """prepare's functions, each giving a file named for what it is and recording that it was asked."""

    def __init__(self, test: unittest.TestCase) -> None:
        self.asked = []
        fakes = {
            "area": lambda cat, counties, regions: self.note("area", Path("area_1.geojson")),
            "clipped_contours": lambda area, bounds, interval, extra: self.note("contours", Path("contours_1.geojson")),
            "clipped_rivers": lambda area: self.note("rivers", (Path("channels_1.geojson"), Path("tributaries_1.geojson"))),
            "river_names": lambda channels: ["淡水河"],
            "name_points": lambda source, features, fields, visible, *selection, **_: self.note(f"points:{fields[0]}", Path(f"points_{fields[0]}.geojson")),
            "features_of": lambda path: [NAMED_POINT],
            "world": lambda world, continents: self.note("world", Path("world_1.geojson")),
            "graticule_lines": lambda step, middle: self.note("graticule", Path("graticule_1.geojson")),
        }
        for name, fake in fakes.items():
            patcher = mock.patch.object(prepare, name, fake)
            patcher.start()
            test.addCleanup(patcher.stop)

    def note(self, what: str, made):
        self.asked.append(what)
        return made


@unittest.skipUnless(catalog.COUNTIES_FILE.exists(), "needs the workspace's counties")
class BuildTaiwanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cat = catalog.load()
        self.fakes = Fakes(self)

    def build(self, **changes):
        made = recipe.normalize(changes, self.cat)
        return translate.build(made, self.cat, Path("out.png"), 100)

    def test_plain_counties_lie_on_the_land_with_their_borders_on_top(self):
        job = self.build(counties={"fill": "plain"})
        self.assertEqual(job.data, [Path("area_1.geojson")])
        self.assertEqual((stack(job)[0], stack(job)[-1]), (translate.LAND, translate.COUNTIES))
        self.assertNotIn("classes", job.meta)
        self.assertEqual(self.fakes.asked, ["area"])

    def test_a_density_map_has_its_classes_under_the_borders_and_tells_the_editor(self):
        job = self.build()
        layers = stack(job)
        fills = [layer for layer in layers if layer.startswith(translate.CLASS_LAYER)]
        self.assertTrue(fills)
        self.assertLess(max(layers.index(f) for f in fills), layers.index(translate.COUNTIES))
        self.assertEqual(sorted(job.meta["classes"]), ["breaks", "counts", "missing", "written"])

    def test_contours_go_over_plain_counties_and_are_named_in_the_legend(self):
        job = self.build(counties={"fill": "plain"}, contours={"show": True})
        self.assertIn(Path("contours_1.geojson"), job.data)
        layers = stack(job)
        self.assertLess(layers.index("contour"), layers.index(translate.COUNTIES))      # under the borders, over the land
        interval = job.meta["contourInterval"]
        self.assertTrue(any(text.startswith(f"首曲線（每 {interval} 公尺") for text in texts(job)), texts(job))

    def test_over_a_density_map_the_lines_go_on_top(self):
        job = self.build(contours={"show": True})
        layers = stack(job)
        self.assertGreater(layers.index("contour"), layers.index(translate.COUNTIES))

    def test_rivers_bring_both_files_and_the_names_offered(self):
        job = self.build(rivers={"show": True})
        self.assertEqual(job.data[1:], [Path("channels_1.geojson"), Path("tributaries_1.geojson")])
        self.assertEqual(job.meta["riverNames"], ["淡水河"])
        self.assertIn(translate.CHANNELS, stack(job))

    def test_names_become_points_only_on_a_zoomed_map(self):
        names_on = {"counties": {"labels": "name"}, "contours": {"show": True, "labels": True}, "rivers": {"show": True, "names": ["淡水河"]}}
        self.build(**names_on)
        self.assertFalse([a for a in self.fakes.asked if a.startswith("points:")])
        job = self.build(view={"center": [121.5, 25.0], "scale": 300000}, **names_on)
        self.assertEqual([a for a in self.fakes.asked if a.startswith("points:")], ["points:LABEL"] * 2 + ["points:RIVER_NAME"])
        layers = stack(job)
        self.assertTrue({"names", "heights", "river_names"} <= set(layers))
        self.assertEqual(layers[-3:], ["names", "river_names", "heights"])        # over every layer of the map

    def test_a_zoomed_map_without_names_asks_for_no_points(self):
        self.build(view={"center": [121.5, 25.0], "scale": 300000}, counties={"labels": "none"})
        self.assertFalse([a for a in self.fakes.asked if a.startswith("points:")])


@unittest.skipUnless(catalog.WORLD_FILE.exists(), "needs the workspace's world")
class BuildWorldTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cat = catalog.load()
        self.codes = catalog.load_world().codes
        self.fakes = Fakes(self)

    def build(self, colour: str = "colour", show: dict | None = None, view=None, **world):
        made = recipe.normalize({"base": "world", "colour": colour, "show": show or {}, "view": view, "world": world}, self.cat, self.codes)
        return translate_world.build(made, Path("out.png"), 100)

    def test_continents_are_layers_of_their_own_named_in_the_legend(self):
        job = self.build(fill="continent")
        parts = [layer for layer in stack(job) if layer.startswith("continent_")]
        self.assertEqual(len(parts), len(catalog.CONTINENTS) + 1)                 # and the rest of the world
        self.assertLess(stack(job).index(parts[-1]), stack(job).index(translate_world.COUNTRIES))
        self.assertTrue(set(catalog.CONTINENTS) <= set(texts(job)))

    def test_in_grey_the_countries_are_one_plain_layer_with_no_legend(self):
        job = self.build(colour="grey", fill="continent")
        self.assertEqual(stack(job), [translate_world.COUNTRIES])
        self.assertFalse(set(catalog.CONTINENTS) & set(texts(job)))

    def test_highlighted_countries_go_on_top(self):
        job = self.build(highlight=self.codes[:2])
        self.assertEqual(stack(job)[-1], translate_world.HIGHLIGHT)
        where = [c["params"]["where"] for c in calls(job, "gp.run") if c["params"].get("output") == translate_world.HIGHLIGHT]
        self.assertEqual(len(where), 1)
        self.assertTrue(all(code in where[0] for code in self.codes[:2]))

    def test_the_whole_world_is_named_by_the_engine_and_a_continent_by_points(self):
        self.build(labels="zh")
        self.assertNotIn("points:", " ".join(self.fakes.asked))
        continent = next(iter(catalog.CONTINENTS))
        job = self.build(labels="zh", continents=[continent])
        self.assertTrue([a for a in self.fakes.asked if a.startswith("points:")])
        self.assertIn("names", stack(job))

    def test_the_graticule_is_drawn_under_the_land_only_when_shown(self):
        job = self.build(show={"graticule": True})
        self.assertEqual(stack(job)[0], translate_world.GRATICULE)
        self.assertIn(Path("graticule_1.geojson"), job.data)
        self.assertNotIn(translate_world.GRATICULE, stack(self.build(show={"graticule": False})))


if __name__ == "__main__":
    unittest.main()
