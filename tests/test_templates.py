import tempfile
import unittest
from pathlib import Path
from unittest import mock

from geomaps import catalog, templates


class FakeCatalog:
    counties = ["臺北市", "新北市", "基隆市", "高雄市"]
    towns = ["臺北市中正區"]

    def extent(self, counties, regions):
        return [120.0, 22.0, 122.0, 25.3] if counties and catalog.MAIN_ISLAND in regions else None


CAT = FakeCatalog()
WORLD = ["TWN", "JPN"]


class OfferedTest(unittest.TestCase):
    def test_every_template_is_a_complete_recipe_with_an_id_of_its_own(self):
        found = templates.offered(CAT, WORLD)
        self.assertEqual(len({t["id"] for t in found}), len(templates.TEMPLATES))
        for template in found:
            self.assertEqual(template["recipe"]["version"], 1)
            self.assertTrue(template["name"] and template["note"])

    def test_templates_differ_where_they_say_they_do(self):
        by_id = {t["id"]: t["recipe"] for t in templates.offered(CAT, WORLD)}
        self.assertEqual(by_id["blank"]["counties"]["fill"], "none")
        self.assertEqual(by_id["grey"]["colour"], "grey")
        self.assertEqual(by_id["region"]["area"]["counties"], ["臺北市", "新北市", "基隆市"])
        self.assertEqual((by_id["world"]["base"], by_id["world"]["page"]["orientation"]), ("world", "landscape"))
        self.assertTrue(by_id["contours"]["contours"]["show"] and by_id["rivers"]["rivers"]["show"])

    def test_each_template_says_which_added_data_sets_it_draws(self):
        needs = {t["id"]: t["needs"] for t in templates.offered(CAT, WORLD)}
        self.assertEqual((needs["rivers"], needs["contours"], needs["region"]), (["rivers"], ["elevation"], ["elevation", "rivers"]))
        self.assertEqual({key for key, value in needs.items() if not value}, {"density", "towns", "aging", "factories", "blank", "grey", "transport", "nature", "rain", "stations", "world"})

    def test_world_maps_are_left_out_without_the_worlds_data(self):
        self.assertNotIn("world", [t["id"] for t in templates.offered(CAT, [])])


class ThumbnailTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)
        self.drawn = []

    def _draw(self, recipe, out, dpi, cat):
        self.drawn.append((recipe["title"], dpi))
        out.write_bytes(b"png")

    def test_a_picture_is_drawn_once_and_then_kept(self):
        first = templates.thumbnail("blank", CAT, WORLD, self.folder, "1.0", self._draw)
        again = templates.thumbnail("blank", CAT, WORLD, self.folder, "1.0", self._draw)
        self.assertEqual(first, again)
        self.assertEqual(self.drawn, [("臺灣縣市空白地圖", templates.THUMBNAIL_DPI)])
        self.assertEqual([f.name for f in self.folder.iterdir()], [first.name])
        self.assertEqual(first.parent, self.folder)

    def test_a_new_version_gets_a_new_picture(self):
        old = templates.thumbnail("blank", CAT, WORLD, self.folder, "1.0", self._draw)
        new = templates.thumbnail("blank", CAT, WORLD, self.folder, "1.1", self._draw)
        self.assertNotEqual(old, new)

    def test_a_failed_drawing_leaves_no_picture_behind(self):
        def fail(recipe, out, dpi, cat):
            out.write_bytes(b"half")
            raise RuntimeError("no engine")
        with self.assertRaises(RuntimeError):
            templates.thumbnail("blank", CAT, WORLD, self.folder, "1.0", fail)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_a_picture_that_came_with_the_application_is_used_as_it_is(self):
        shipped = self.folder / "shipped"
        made = templates.thumbnail("blank", CAT, WORLD, shipped, "1.0", self._draw)
        found = templates.thumbnail("blank", CAT, WORLD, self.folder / "cache", "1.0", self._draw, shipped=shipped)
        self.assertEqual(found, made)
        self.assertEqual(len(self.drawn), 1)
        self.assertFalse((self.folder / "cache").exists())

    def test_no_picture_is_drawn_of_a_data_set_not_added(self):
        # No picture of the agencies' rivers or heights comes with the program, or is drawn without them.
        with mock.patch.object(catalog, "PACKS_FOLDER", self.folder / "no-packs"):
            with self.assertRaises(templates.NeedsPacks):
                templates.thumbnail("rivers", CAT, WORLD, self.folder, "1.0", self._draw)
            templates.thumbnail("blank", CAT, WORLD, self.folder, "1.0", self._draw)
        self.assertEqual([title for title, _ in self.drawn], ["臺灣縣市空白地圖"])

    def test_an_unknown_template_is_refused(self):
        with self.assertRaises(templates.UnknownTemplate):
            templates.thumbnail("../../etc", CAT, WORLD, self.folder, "1.0", self._draw)
