import unittest
from pathlib import Path

from geomaps import paths

HOME, WORKSPACE = Path("/Users/teacher"), Path("/work/geo")


class DevelopmentTest(unittest.TestCase):
    def test_everything_is_in_the_workspace(self):
        p = paths.resolve({}, HOME, WORKSPACE, "darwin")
        self.assertFalse(p.installed)
        for path in (p.engine, p.font_home, p.cache, p.counties, p.world, p.elevation, p.river_channels, p.state, p.packs):
            self.assertIn(WORKSPACE, path.parents)

    def test_added_data_sets_are_in_the_packs_folder(self):
        p = paths.resolve({}, HOME, WORKSPACE, "darwin")
        self.assertEqual(p.packs, WORKSPACE / "data" / "packs")
        self.assertEqual(p.elevation, p.packs / "elevation" / "dem_20m.tif")
        self.assertEqual(p.river_channels, p.packs / "river-channels" / "riverpoly.shp")
        self.assertEqual(p.river_tributaries, p.packs / "river-tributaries" / "riverlin.shp")
        self.assertEqual(p.faults, p.packs / "faults" / "fault_lines.geojson")

    def test_the_packs_folder_can_be_put_elsewhere(self):
        # The page tests start some files with no data sets added, and some with them.
        p = paths.resolve({paths.PACKS_VARIABLE: "/tmp/none"}, HOME, WORKSPACE, "darwin")
        self.assertEqual((p.packs, p.elevation.parents[1]), (Path("/tmp/none"), Path("/tmp/none")))

    def test_nothing_is_carried_unless_said(self):
        # In development the rivers are added like the elevation model; the page tests may give a carried folder.
        self.assertIsNone(paths.resolve({}, HOME, WORKSPACE, "darwin").carried)
        p = paths.resolve({paths.CARRIED_VARIABLE: "/tmp/carried"}, HOME, WORKSPACE, "darwin")
        self.assertEqual(p.carried, Path("/tmp/carried"))
        self.assertEqual(p.river_channels, Path("/tmp/carried/river-channels/riverpoly.shp"))
        self.assertEqual(p.elevation, p.packs / "elevation" / "dem_20m.tif")

    def test_the_state_folder_can_be_put_elsewhere(self):
        # The page tests give each file a folder of its own, so each starts as a first launch would.
        self.assertEqual(paths.resolve({paths.STATE_VARIABLE: "/tmp/x"}, HOME, WORKSPACE, "darwin").state, Path("/tmp/x"))


class InstalledTest(unittest.TestCase):
    ENV = {paths.RESOURCES_VARIABLE: "/Applications/Maps.app/Contents/Resources"}

    def test_shipped_files_are_under_resources(self):
        p = paths.resolve(self.ENV, HOME, WORKSPACE, "darwin")
        root = Path(self.ENV[paths.RESOURCES_VARIABLE])
        self.assertTrue(p.installed)
        for path in (p.engine, p.font_home, p.counties, p.world):
            self.assertIn(root, path.parents)

    def test_added_data_sets_are_kept_with_the_users_files(self):
        # The elevation model is the teacher's own download: an update must not lose it.
        p = paths.resolve(self.ENV, HOME, WORKSPACE, "darwin")
        own = HOME / "Library" / "Application Support" / paths.APP_FOLDER
        self.assertEqual(p.packs, own / "packs")
        self.assertIn(p.packs, p.elevation.parents)
        self.assertNotIn(p.cache, p.packs.parents)                 # emptying the cache keeps them

    def test_the_faults_are_the_teachers_never_the_applications(self):
        # Their licence does not allow the program to carry them, even with a carried folder named.
        p = paths.resolve({**self.ENV, paths.CARRIED_VARIABLE: "/tmp/c"}, HOME, WORKSPACE, "darwin")
        self.assertEqual(p.faults, p.packs / "faults" / "fault_lines.geojson")
        self.assertNotIn(Path(self.ENV[paths.RESOURCES_VARIABLE]), p.faults.parents)

    def test_the_rivers_come_with_the_application(self):
        p = paths.resolve(self.ENV, HOME, WORKSPACE, "darwin")
        root = Path(self.ENV[paths.RESOURCES_VARIABLE])
        self.assertEqual(p.carried, root / "data" / "packs")
        self.assertEqual(p.river_channels, p.carried / "river-channels" / "riverpoly.shp")
        self.assertEqual(p.river_tributaries, p.carried / "river-tributaries" / "riverlin.shp")
        # Not to be put elsewhere: what the application carries is what it was built with.
        self.assertEqual(paths.resolve({**self.ENV, paths.CARRIED_VARIABLE: "/tmp/c"}, HOME, WORKSPACE, "darwin").carried, p.carried)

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


class AddedDataPlacesTest(unittest.TestCase):
    def test_each_part_is_read_from_the_file_the_paths_name(self):
        from geomaps import packs
        for folder, main in (paths.ELEVATION_AT, paths.CHANNELS_AT, paths.TRIBUTARIES_AT):
            self.assertIn(main, packs.PARTS[folder].files)
