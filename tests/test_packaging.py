"""The Mac application's description of itself, which decides how the system treats it."""
import importlib.util
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_mac", REPO / "packaging/build_mac.py")
build_mac = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_mac)


class InfoPlistTest(unittest.TestCase):
    def setUp(self):
        self.info = build_mac.info_plist("1.2.3")

    def test_runs_the_shell_as_an_ordinary_application(self):
        self.assertEqual(self.info["CFBundleExecutable"], build_mac.EXECUTABLE)
        self.assertNotIn("LSUIElement", self.info)               # it has a window, a Dock icon and a menu bar
        self.assertEqual(self.info["CFBundleShortVersionString"], "1.2.3")

    def test_needs_the_system_the_shell_is_compiled_for(self):
        self.assertEqual(self.info["LSMinimumSystemVersion"], "13.0")
        self.assertIn(f"macos{self.info['LSMinimumSystemVersion']}", build_mac.SWIFT_TARGET)

    def test_owns_recipe_files(self):
        declared = self.info["UTExportedTypeDeclarations"][0]
        self.assertEqual(declared["UTTypeTagSpecification"]["public.filename-extension"], ["geomap"])
        self.assertIn("public.json", declared["UTTypeConformsTo"])
        opened = self.info["CFBundleDocumentTypes"][0]
        self.assertEqual(opened["LSItemContentTypes"], [declared["UTTypeIdentifier"]])
        self.assertEqual(opened["LSHandlerRank"], "Owner")

    def test_speaks_traditional_chinese_only(self):
        # With one language declared the system's own panels (open, save) come up in it whatever the Mac is set to.
        self.assertEqual(self.info["CFBundleDevelopmentRegion"], "zh-Hant")
        self.assertEqual(self.info["CFBundleLocalizations"], ["zh-Hant"])

    def test_names_the_icon_the_build_copies(self):
        self.assertTrue((REPO / "packaging" / f"{self.info['CFBundleIconFile']}.icns").is_file())

    def test_recipe_extension_matches_the_page(self):
        page = (REPO / "editor/static/files.js").read_text(encoding="utf-8")
        self.assertIn(f'RECIPE_EXTENSION = "{build_mac.RECIPE_EXTENSION}"', page)


class AddedDataTest(unittest.TestCase):
    """The elevation model is the teacher's own download: nothing of it goes into the application. The rivers do."""

    def test_the_data_copied_in_is_the_programs_own(self):
        self.assertEqual(sorted(build_mac.DATA.values()), ["climate", *["overlays"] * 7, "stations", "territory", "territory", "world"])
        self.assertFalse(any(name.startswith(build_mac.ADDED_DATA_NAMES) for name in map(lambda p: Path(p).name, build_mac.DATA)))

    def test_no_prepared_layer_of_added_data_is_kept(self):
        self.assertFalse(any(kind.startswith(build_mac.ADDED_DATA_NAMES) for kind in build_mac.PREPARED_KINDS))

    def test_every_file_and_prepared_layer_of_added_data_is_named(self):
        from geomaps import packs, prepare
        for part in packs.PARTS.values():
            carried = packs.PACK_OF_PART[part.id] in packs.CARRIED_PACKS
            for name in part.files:
                self.assertEqual(name.startswith(build_mac.ADDED_DATA_NAMES), not carried, name)
            for kind in prepare.KINDS_OF_PART[part.id]:
                self.assertEqual(f"{kind}_1.geojson".startswith(build_mac.ADDED_DATA_NAMES), not carried, kind)

    def test_the_rivers_cut_for_the_templates_are_kept(self):
        self.assertTrue({"channels_", "tributaries_"} <= set(build_mac.PREPARED_KINDS))

    def test_the_notice_and_the_instructions_name_the_data_sets_the_program_knows(self):
        from geomaps import packs
        notice = build_mac.notice("0", "3")
        for text, where in ((notice, "NOTICE"), ((REPO / "editor/help.md").read_text(encoding="utf-8"), "help.md"),
                            ((REPO / "packaging/安裝說明-Mac.md").read_text(encoding="utf-8"), "安裝說明")):
            for part in packs.PARTS.values():
                self.assertIn(part.number, text, f"{where}: {part.title}")
        for part in packs.PARTS.values():
            self.assertIn(f"{part.agency} ", notice)

    def test_templates_are_drawn_with_no_data_added(self):
        self.assertIn("NeedsPacks", build_mac.DRAW_TEMPLATES)
        self.assertIn('"GEOMAPS_PACKS"', Path(build_mac.__file__).read_text(encoding="utf-8"))

    def test_a_file_made_from_added_data_is_found(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            resources = Path(folder)
            (resources / "data/prepared").mkdir(parents=True)
            (resources / "data/prepared/area_1.geojson").write_text("{}")
            self.assertEqual(build_mac.shipped_added_data(resources), [])
            (resources / "data/prepared/channels_1.geojson").write_text("{}")         # the rivers, carried
            self.assertEqual(build_mac.shipped_added_data(resources), [])
            (resources / "data/prepared/contours_1.geojson").write_text("{}")
            self.assertEqual(build_mac.shipped_added_data(resources), ["data/prepared/contours_1.geojson"])

    @unittest.skipUnless(all(source.exists() for source in build_mac.CARRIED_SOURCES), "needs the agencies' river zips in data/raw")
    def test_the_rivers_go_in_as_the_agency_serves_them_and_as_a_known_edition(self):
        import tempfile
        from geomaps import packs
        with tempfile.TemporaryDirectory() as folder:
            resources = Path(folder)
            build_mac.add_carried(resources)
            carried = resources / "data/packs"
            status = packs.pack_status(resources / "no-packs", "rivers", carried)
            self.assertTrue(status["available"] and status["carried"])
            self.assertTrue(all(part["verified"] for part in status["parts"]))
            self.assertEqual(sorted(p.name for p in carried.iterdir()), ["river-channels", "river-tributaries"])
            # The application may be put where every account on the Mac runs it: each of them reads the rivers.
            for path in [carried, *carried.rglob("*")]:
                self.assertEqual(path.stat().st_mode & 0o755, 0o755 if path.is_dir() else 0o644, path)

    def test_takes_data_dropped_on_its_icon_without_claiming_it(self):
        data = build_mac.info_plist("1.0")["CFBundleDocumentTypes"][1]
        self.assertEqual(data["LSHandlerRank"], "None")
        self.assertEqual(set(data["LSItemContentTypes"]), {"public.zip-archive", "public.tiff", "public.folder"})


if __name__ == "__main__":
    unittest.main()
