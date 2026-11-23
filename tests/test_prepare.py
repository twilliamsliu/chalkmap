import dataclasses
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from geomaps import catalog, prepare


class CachePathTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.source = Path(self.folder.name) / "source.dat"
        self.source.write_text("one")
        patcher = mock.patch.object(catalog, "CACHE", Path(self.folder.name) / "cache")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_same_inputs_give_the_same_file(self):
        self.assertEqual(prepare._path("k", [self.source], "a", [1, 2]), prepare._path("k", [self.source], "a", [1, 2]))

    def test_different_bounds_give_different_files(self):
        # Two recipes can share an area file yet trace different windows; they must not share contours.
        first = prepare._path("contours", [self.source], "area.geojson", [118.1, 21.7, 122.1, 25.6], 50, [])
        second = prepare._path("contours", [self.source], "area.geojson", [120.0, 21.7, 122.1, 25.6], 50, [])
        self.assertNotEqual(first, second)

    def test_a_replaced_source_gives_a_different_file(self):
        before = prepare._path("k", [self.source], "a")
        self.source.write_text("a longer second version")
        self.assertNotEqual(before, prepare._path("k", [self.source], "a"))

    def installed(self, prepared: Path) -> None:
        patcher = mock.patch.object(catalog, "PATHS", dataclasses.replace(catalog.PATHS, installed=True, prepared=prepared))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_file_that_came_with_the_application_is_used(self):
        shipped = Path(self.folder.name) / "prepared"
        self.installed(shipped)
        own = prepare._path("k", [self.source], "a")
        self.assertEqual(own.parent, catalog.CACHE)
        shipped.mkdir()
        (shipped / own.name).write_text("{}")
        self.assertEqual(prepare._path("k", [self.source], "a"), shipped / own.name)

    def test_installed_a_source_is_known_by_name_and_size_not_time(self):
        # Packing an application does not keep its files' times to the nanosecond.
        import os
        self.installed(Path(self.folder.name) / "prepared")
        before = prepare._path("k", [self.source], "a")
        os.utime(self.source, (1, 1))
        self.assertEqual(before, prepare._path("k", [self.source], "a"))

    def test_installed_an_added_data_set_is_known_by_its_time(self):
        # A teacher's data set is written on this computer: replacing it must not reuse what was made from the old one.
        import os
        self.installed(Path(self.folder.name) / "prepared")
        added = Path(self.folder.name) / "packs" / "river-channels" / "riverpoly.shp"
        added.parent.mkdir(parents=True)
        added.write_text("one")
        with mock.patch.object(catalog, "PACKS_FOLDER", added.parents[1]):
            before = prepare._path("channels", [added], "a")
            os.utime(added, (1, 1))
            self.assertNotEqual(before, prepare._path("channels", [added], "a"))

    def test_what_was_made_from_a_replaced_data_set_is_forgotten(self):
        catalog.CACHE.mkdir(parents=True)
        names = ["contours_aaa.geojson", "raw_contours_bbb.geojson", "channels_ccc.geojson", "tributaries_ddd.geojson",
                 "area_eee.geojson", "outlines_fff.geojson"]
        for name in names:
            (catalog.CACHE / name).write_text("{}")
        self.assertEqual(prepare.forget(["elevation"]), 2)
        self.assertEqual(prepare.forget(["river-channels", "river-tributaries"]), 2)
        self.assertEqual(sorted(f.name for f in catalog.CACHE.iterdir()), ["area_eee.geojson", "outlines_fff.geojson"])

    def test_installed_another_version_shares_nothing_prepared(self):
        # A release may change a data file without changing its size: nothing made from the old one may be used.
        self.installed(Path(self.folder.name) / "prepared")
        before = prepare._path("k", [self.source], "a")
        with mock.patch.object(catalog, "VERSION", "9.9.9"):
            self.assertNotEqual(before, prepare._path("k", [self.source], "a"))

    def test_two_threads_writing_the_same_file_do_not_take_each_others_draft(self):
        import threading
        target = prepare._path("k", [self.source], "a")
        target.parent.mkdir(parents=True, exist_ok=True)
        drafts, together = [], threading.Barrier(2)       # both alive at once: a finished thread's number can be given out again

        def work() -> None:
            drafts.append(prepare._draft(target))
            together.wait(timeout=5)

        workers = [threading.Thread(target=work) for _ in range(2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        self.assertEqual(len(set(drafts)), 2)

    def test_writing_leaves_no_draft_behind(self):
        target = prepare._path("k", [self.source], "a")
        prepare._write(target, {"type": "FeatureCollection", "features": []})
        self.assertTrue(target.exists())
        self.assertEqual([p.name for p in target.parent.iterdir()], [target.name])


if __name__ == "__main__":
    unittest.main()
