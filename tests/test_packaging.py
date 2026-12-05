"""The Mac application's description of itself, which decides how the system treats it."""
import contextlib
import importlib.util
import io
import json
import re
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_mac", REPO / "packaging/build_mac.py")
build_mac = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_mac)
sys.modules["build_mac"] = build_mac                    # as the other build scripts import it
spec = importlib.util.spec_from_file_location("build_full", REPO / "packaging/build_full.py")
build_full = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_full)
spec = importlib.util.spec_from_file_location("build_packs", REPO / "packaging/build_packs.py")
build_packs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_packs)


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
        self.assertEqual(declared["UTTypeTagSpecification"]["public.filename-extension"], ["chalkmap", "geomap"])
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
    """The elevation model is the user's own download: nothing of it goes into the application. The rivers do."""

    def test_the_data_copied_in_is_the_programs_own(self):
        overlays = {overlay.file for overlay in build_mac.OVERLAYS} - set(build_mac.NOT_CARRIED)
        self.assertEqual(sorted(build_mac.DATA.values()),
                         ["climate", *["overlays"] * len(overlays), "stations", *["territory"] * 3, "world"])
        self.assertFalse(any(name.startswith(build_mac.ADDED_DATA_NAMES) for name in map(lambda p: Path(p).name, build_mac.DATA)))

    def test_the_faults_are_not_carried(self):
        # The fault layer is withheld: its file is not licensed to be passed on.
        self.assertIn("fault_lines.geojson", build_mac.NOT_CARRIED)
        self.assertNotIn("overlays/fault_lines.geojson", build_mac.DATA)
        with tempfile.TemporaryDirectory() as folder:
            resources = Path(folder)
            (resources / "data/overlays").mkdir(parents=True)
            (resources / "data/overlays/earthquakes.geojson").write_text("{}")
            self.assertEqual(build_mac.not_carried(resources), [])
            (resources / "data/overlays/fault_lines.geojson").write_text("{}")
            self.assertEqual(build_mac.not_carried(resources), ["data/overlays/fault_lines.geojson"])

    def test_no_prepared_layer_of_added_data_is_kept(self):
        self.assertFalse(any(kind.startswith(build_mac.ADDED_DATA_NAMES) for kind in build_mac.PREPARED_KINDS))

    def test_every_file_and_prepared_layer_of_added_data_is_named(self):
        from geomaps import packs, prepare
        for part in packs.PARTS.values():               # the rivers too: the user installs them
            for name in part.files:
                self.assertTrue(name.startswith(build_mac.ADDED_DATA_NAMES), name)
            for kind in prepare.KINDS_OF_PART[part.id]:
                self.assertTrue(f"{kind}_1.geojson".startswith(build_mac.ADDED_DATA_NAMES), kind)

    def test_the_notice_and_the_instructions_name_the_data_sets_the_program_knows(self):
        from geomaps import packs
        notice = build_mac.notice("0", "3")
        for text, where in ((notice, "NOTICE"), ((REPO / "editor/help.md").read_text(encoding="utf-8"), "help.md"),
                            ((REPO / "packaging/安裝說明-Mac.md").read_text(encoding="utf-8"), "安裝說明")):
            for part in packs.PARTS.values():
                self.assertIn(part.number, text, f"{where}: {part.title}")
        for part in packs.PARTS.values():
            if packs.PACK_OF_PART[part.id] not in packs.WITHHELD_PACKS:
                self.assertIn(f"{part.agency} ", notice)

    def test_a_withheld_data_set_is_said_to_be_not_offered_not_how_to_add_it(self):
        notice = build_mac.notice("0", "3")
        for text, where in ((notice, "NOTICE"), ((REPO / "editor/help.md").read_text(encoding="utf-8"), "help.md"),
                            ((REPO / "packaging/安裝說明-Mac.md").read_text(encoding="utf-8"), "安裝說明")):
            self.assertNotIn("fault_4326_v2.json", text, where)
            self.assertIn("活動斷層", text, where)

    def test_templates_are_drawn_with_no_data_added(self):
        self.assertIn("NeedsPacks", build_mac.DRAW_TEMPLATES)
        self.assertIn('"CHALKMAP_PACKS"', Path(build_mac.__file__).read_text(encoding="utf-8"))

    def test_a_file_made_from_added_data_is_found(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            resources = Path(folder)
            (resources / "data/prepared").mkdir(parents=True)
            (resources / "data/prepared/area_1.geojson").write_text("{}")
            self.assertEqual(build_mac.shipped_added_data(resources), [])
            (resources / "data/prepared/channels_1.geojson").write_text("{}")         # the rivers: the user's to install
            (resources / "data/prepared/contours_1.geojson").write_text("{}")
            self.assertEqual(build_mac.shipped_added_data(resources), ["data/prepared/channels_1.geojson", "data/prepared/contours_1.geojson"])

    @unittest.skipUnless(all(source.exists() for source in build_mac.RIVER_SOURCES), "needs the agencies' river zips in data/raw")
    def test_the_river_pack_is_the_agencys_files_and_installs_as_the_edition_known(self):
        import tempfile
        import zipfile
        from geomaps import packs
        with tempfile.TemporaryDirectory() as folder:
            pack = build_packs.build_rivers(Path(folder))          # checks itself by installing
            self.assertEqual(pack.name, Path(packs.PACKS["rivers"].bundle).name)
            with zipfile.ZipFile(pack) as packed:
                for source in build_mac.RIVER_SOURCES:
                    with zipfile.ZipFile(source) as agency:
                        for member in agency.infolist():
                            if not member.is_dir():
                                self.assertEqual(packed.read(member.filename), agency.read(member), member.filename)
                self.assertIn(build_packs.NOTE_NAME, packed.namelist())

    def test_takes_data_dropped_on_its_icon_without_claiming_it(self):
        data = build_mac.info_plist("1.0")["CFBundleDocumentTypes"][1]
        self.assertEqual(data["LSHandlerRank"], "None")
        self.assertEqual(set(data["LSItemContentTypes"]), {"public.zip-archive", "public.tiff", "public.folder"})


class NamesTest(unittest.TestCase):
    """Released as Chalkmap; what a user sees stays 地理出圖."""

    def test_the_bundle_and_its_program_are_named_chalkmap(self):
        info = build_mac.info_plist("1.2.3")
        self.assertEqual((build_mac.BUNDLE_NAME, info["CFBundleExecutable"]), ("Chalkmap", "Chalkmap"))
        self.assertEqual(info["CFBundleName"], build_mac.BUNDLE_NAME)        # the Finder localises only a bundle named so
        self.assertIs(info["LSHasLocalizedDisplayName"], True)
        self.assertEqual(build_mac.DISPLAY_NAME, "地理出圖")
        self.assertEqual(build_mac.ARCHIVE_NAME.format(version="1.2.3"), "chalkmap-1.2.3-mac-arm64.zip")

    def test_the_identifiers_are_the_new_ones(self):
        info = build_mac.info_plist("1.2.3")
        self.assertEqual(info["CFBundleIdentifier"], "io.github.twilliamsliu.chalkmap")
        self.assertTrue(info["UTExportedTypeDeclarations"][0]["UTTypeIdentifier"].startswith(info["CFBundleIdentifier"] + "."))
        self.assertNotIn("geo-teacher-maps", json.dumps(info))

    def test_the_notice_names_the_project(self):
        self.assertTrue(build_mac.notice("1.2.3", "3.13").startswith("# Chalkmap 地理出圖 1.2.3"))


class PinsTest(unittest.TestCase):
    """The engine and the Python runtime are checked against packaging/pins.json before they go in."""

    def test_the_pins_name_the_releases_and_their_checksums(self):
        pins = json.loads((REPO / "packaging/pins.json").read_text(encoding="utf-8"))
        hexadecimal = re.compile(r"^[0-9a-f]{64}$")
        for value in (pins["engine"]["tarball"]["sha256"], pins["engine"]["binary"]["sha256"], pins["python"]["binary"]["sha256"],
                      pins["python"]["library"]["sha256"], pins["python"]["bundled_tree"]["sha256"]):
            self.assertRegex(value, hexadecimal)
        self.assertIn("/releases/", pins["engine"]["tarball"]["url"])
        self.assertTrue(pins["python"]["tarball"]["file"].startswith(f"cpython-{pins['python']['version']}+{pins['python']['release_tag']}-"))
        self.assertEqual(build_mac.ENGINE.name, pins["engine"]["folder"])

    def test_a_folder_s_digest_covers_its_files_and_links_and_leaves_out_compiled_copies(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "lib/__pycache__").mkdir(parents=True)
            (root / "lib/a.py").write_text("a")
            (root / "bin").mkdir()
            (root / "bin/python3.13").write_text("binary")
            (root / "bin/python3").symlink_to("python3.13")
            first = build_mac.tree_digest(root)
            self.assertEqual(first[1], 3)
            (root / "lib/__pycache__/a.cpython-313.pyc").write_text("compiled")
            (root / "lib/b.pyc").write_text("compiled")
            self.assertEqual(build_mac.tree_digest(root), first)
            (root / "lib/a.py").write_text("changed")
            self.assertNotEqual(build_mac.tree_digest(root), first)
            (root / "lib/a.py").write_text("a")
            (root / "bin/python3").unlink()
            (root / "bin/python3").symlink_to("elsewhere")
            self.assertNotEqual(build_mac.tree_digest(root), first)

    def test_a_runtime_that_is_not_the_pinned_one_stops_the_build(self):
        pins = {"version": "3.13.18", "binary": {"path": "bin/python3.13", "sha256": "0" * 64},
                "library": {"path": "lib/libpython3.13.dylib", "sha256": "0" * 64}, "bundled_tree": {"sha256": "0" * 64, "entries": 1}}
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            with self.assertRaises(SystemExit) as stopped:
                build_mac.check_python(runtime, pins)
            self.assertIn("no bin/python3.13", str(stopped.exception))
            (runtime / "bin").mkdir()
            (runtime / "lib").mkdir()
            (runtime / "bin/python3.13").write_text("not python")
            (runtime / "lib/libpython3.13.dylib").write_text("not python")
            with self.assertRaises(SystemExit) as stopped:
                build_mac.check_python(runtime, pins)
            self.assertIn("not the pinned one", str(stopped.exception))
            good = {**pins, "binary": {**pins["binary"], "sha256": build_mac.sha256_of(runtime / "bin/python3.13")},
                    "library": {**pins["library"], "sha256": build_mac.sha256_of(runtime / "lib/libpython3.13.dylib")}}
            build_mac.check_python(runtime, good)
            with self.assertRaises(SystemExit):
                build_mac.check_bundled_python(runtime, good)
            digest, count = build_mac.tree_digest(runtime)
            build_mac.check_bundled_python(runtime, {**good, "bundled_tree": {"sha256": digest, "entries": count}})

    def test_an_engine_that_is_not_the_pinned_one_stops_the_build(self):
        with tempfile.TemporaryDirectory() as folder:
            here = Path(folder)
            engine = here / "rustgis-cli-9-macos-aarch64"
            engine.mkdir()
            (engine / "rustgis-cli").write_bytes(b"engine")
            right = build_mac.sha256_of(engine / "rustgis-cli")
            pins = {"folder": engine.name, "binary": {"path": "rustgis-cli", "sha256": right}, "tarball": {"sha256": "0" * 64}}
            with contextlib.redirect_stdout(io.StringIO()) as said:
                build_mac.check_engine(pins, engine, here / "absent.tar.gz")           # no archive kept: the program alone
            self.assertIn("checked by its own checksum only", said.getvalue())
            with self.assertRaises(SystemExit):
                build_mac.check_engine({**pins, "binary": {**pins["binary"], "sha256": "0" * 64}}, engine, here / "absent.tar.gz")
            tarball = here / "engine.tar.gz"
            with tarfile.open(tarball, "w:gz") as archive:
                archive.add(engine / "rustgis-cli", f"{engine.name}/rustgis-cli")
            with self.assertRaises(SystemExit):                                         # the archive is not the pinned one
                build_mac.check_engine(pins, engine, tarball)
            build_mac.check_engine({**pins, "tarball": {"sha256": build_mac.sha256_of(tarball)}}, engine, tarball)
            (engine / "rustgis-cli").write_bytes(b"other")                              # the program is not the archive's
            with self.assertRaises(SystemExit):
                build_mac.check_engine({**pins, "binary": {**pins["binary"], "sha256": build_mac.sha256_of(engine / "rustgis-cli")},
                                        "tarball": {"sha256": build_mac.sha256_of(tarball)}}, engine, tarball)

    @unittest.skipUnless(build_mac.ENGINE.exists(), "needs the workspace's engine")
    def test_the_workspace_s_engine_is_the_pinned_one(self):
        build_mac.check_engine()


if __name__ == "__main__":
    unittest.main()


class FullDownloadTest(unittest.TestCase):
    def test_the_program_goes_in_as_it_is_and_the_packs_beside_it(self):
        import zipfile
        with tempfile.TemporaryDirectory() as folder:
            here = Path(folder)
            program = here / "chalkmap-1.0.0-mac-arm64.zip"
            with zipfile.ZipFile(program, "w") as z:
                z.writestr("Chalkmap.app/Contents/MacOS/Chalkmap", b"program")
                link = zipfile.ZipInfo("Chalkmap.app/Contents/Frameworks/Current")
                link.external_attr = (0o120755 << 16)                    # a symbolic link, as ditto stores it
                z.writestr(link, b"A")
            pack = here / "chalkmap-pack-rivers-2020.10.zip"
            pack.write_bytes(b"PK pack")
            (here / "out").mkdir()
            full = build_full.build(program, [pack], here / "out")
            self.assertEqual(full.name, "chalkmap-1.0.0-mac-arm64-full.zip")
            with zipfile.ZipFile(full) as z:
                names = z.namelist()
                self.assertIn(f"{build_full.PACKS_FOLDER}/chalkmap-pack-rivers-2020.10.zip", names)
                self.assertIn(f"{build_full.PACKS_FOLDER}/{build_full.NOTE_NAME}", names)
                self.assertEqual(z.read(f"{build_full.PACKS_FOLDER}/chalkmap-pack-rivers-2020.10.zip"), b"PK pack")
                self.assertEqual(z.getinfo("Chalkmap.app/Contents/Frameworks/Current").external_attr >> 16, 0o120755)
                self.assertEqual(z.read("Chalkmap.app/Contents/MacOS/Chalkmap"), b"program")
