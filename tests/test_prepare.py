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

    def test_writing_leaves_no_draft_behind(self):
        target = prepare._path("k", [self.source], "a")
        prepare._write(target, {"type": "FeatureCollection", "features": []})
        self.assertTrue(target.exists())
        self.assertEqual([p.name for p in target.parent.iterdir()], [target.name])


if __name__ == "__main__":
    unittest.main()
