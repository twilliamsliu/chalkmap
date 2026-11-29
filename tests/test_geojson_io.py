import json
import tempfile
import unittest
from pathlib import Path

from geomaps import geojson_io, sheet


class GeoJsonIoTest(unittest.TestCase):
    def setUp(self):
        self.here = Path(tempfile.mkdtemp())

    def test_a_collection_is_written_as_the_prep_scripts_always_wrote_it(self):
        features = [{"type": "Feature", "properties": {"NAME": "臺北市"}, "geometry": None}]
        compact, spaced = self.here / "a.geojson", self.here / "b.geojson"
        geojson_io.write_collection(compact, features)
        geojson_io.write_collection(spaced, features, compact=False)
        collection = {"type": "FeatureCollection", "features": features}
        self.assertEqual(compact.read_text(encoding="utf-8"), json.dumps(collection, ensure_ascii=False, separators=(",", ":")))
        self.assertEqual(spaced.read_text(encoding="utf-8"), json.dumps(collection, ensure_ascii=False))
        self.assertEqual(geojson_io.read_features(compact), features)

    def test_a_file_written_through_a_draft_is_there_whole_or_not_at_all(self):
        target, draft = self.here / "out.json", self.here / "draft.json"
        with geojson_io.replaced(target, draft) as writing:
            writing.write_text("whole")
        self.assertEqual((target.read_text(), draft.exists()), ("whole", False))
        with self.assertRaises(RuntimeError), geojson_io.replaced(self.here / "never.json", draft) as writing:
            writing.write_text("half")
            raise RuntimeError("stopped")
        self.assertEqual(((self.here / "never.json").exists(), draft.exists()), (False, False))


class LegendDashTest(unittest.TestCase):
    def test_a_pattern_that_would_never_advance_is_drawn_solid(self):
        paper = sheet.Sheet("Noto Sans TC", 100, 100)
        for dash in ([], [0, 0]):
            before = len(paper.commands)
            paper.dashes(sheet.Rect(0, 0, 10, 1), "#000000", 1, dash)
            self.assertEqual(len(paper.commands) - before > 0, True, dash)


if __name__ == "__main__":
    unittest.main()
