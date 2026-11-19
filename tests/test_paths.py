import unittest
from pathlib import Path

from geomaps import paths

HOME, WORKSPACE = Path("/Users/teacher"), Path("/work/geo")


class DevelopmentTest(unittest.TestCase):
    def test_everything_is_in_the_workspace(self):
        p = paths.resolve({}, HOME, WORKSPACE, "darwin")
        self.assertFalse(p.installed)
        for path in (p.engine, p.font_home, p.cache, p.counties, p.world, p.elevation, p.river_channels, p.state):
            self.assertIn(WORKSPACE, path.parents)

    def test_the_state_folder_can_be_put_elsewhere(self):
        # The page tests give each file a folder of its own, so each starts as a first launch would.
        self.assertEqual(paths.resolve({paths.STATE_VARIABLE: "/tmp/x"}, HOME, WORKSPACE, "darwin").state, Path("/tmp/x"))


class InstalledTest(unittest.TestCase):
    ENV = {paths.RESOURCES_VARIABLE: "/Applications/Maps.app/Contents/Resources"}

    def test_shipped_files_are_under_resources(self):
        p = paths.resolve(self.ENV, HOME, WORKSPACE, "darwin")
        root = Path(self.ENV[paths.RESOURCES_VARIABLE])
        self.assertTrue(p.installed)
        for path in (p.engine, p.font_home, p.counties, p.world, p.elevation, p.river_channels, p.river_tributaries):
            self.assertIn(root, path.parents)

    def test_nothing_is_written_inside_the_application(self):
        # The application may be read-only, and replacing it for an update must not lose anything.
        p = paths.resolve(self.ENV, HOME, WORKSPACE, "darwin")
        self.assertNotIn(Path(self.ENV[paths.RESOURCES_VARIABLE]), p.cache.parents)
        self.assertEqual(p.state, HOME / "Library" / "Application Support" / paths.APP_FOLDER)
        self.assertTrue(p.state != p.cache and p.cache not in p.state.parents)        # emptying the cache keeps it
        self.assertEqual(p.cache, HOME / "Library/Application Support" / paths.APP_FOLDER / "cache")

    def test_windows_uses_local_app_data_and_an_exe(self):
        env = {**self.ENV, "LOCALAPPDATA": "C:/Users/teacher/AppData/Local"}
        p = paths.resolve(env, HOME, WORKSPACE, "win32")
        self.assertEqual(p.engine.name, "rustgis-cli.exe")
        self.assertEqual(p.cache, Path("C:/Users/teacher/AppData/Local") / paths.APP_FOLDER / "cache")

    def test_the_cache_can_be_put_elsewhere(self):
        p = paths.resolve({**self.ENV, paths.CACHE_VARIABLE: "/tmp/elsewhere"}, HOME, WORKSPACE, "darwin")
        self.assertEqual(p.cache, Path("/tmp/elsewhere"))


if __name__ == "__main__":
    unittest.main()
