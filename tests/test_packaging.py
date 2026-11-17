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


if __name__ == "__main__":
    unittest.main()
