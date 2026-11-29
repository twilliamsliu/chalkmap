from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from geomaps import faults
from tests import pack_files as pf

REPO = Path(__file__).resolve().parents[1]


def layer(features: list | None = None) -> dict:
    return {"type": "FeatureCollection", "features": pf.FAULT_FEATURES if features is None else features}


def feature(props: dict, geometry: dict) -> dict:
    return {"type": "Feature", "properties": props, "geometry": geometry}


class ConvertTest(unittest.TestCase):
    def test_one_feature_for_each_fault_and_kind_named_and_rounded(self):
        out = faults.convert(layer())
        keys = [(f["properties"]["KIND"], f["properties"]["NAME"]) for f in out["features"]]
        self.assertEqual(keys, [("fault", "大茅埔-雙冬斷層"), ("fault", "車籠埔斷層"), ("fault_inferred", "車籠埔斷層")])
        self.assertTrue(all(f["geometry"]["type"] == "MultiLineString" for f in out["features"]))
        seen = out["features"][1]["geometry"]["coordinates"]
        self.assertEqual(seen, [[[120.701235, 24.1], [120.71, 24.2]]])            # 6 places, the height dropped
        self.assertEqual(len(out["features"][0]["geometry"]["coordinates"]), 2)     # both traces of the fault
        self.assertEqual(faults.counts(out), (3, 2, 2))

    def test_the_kind_follows_the_pattern(self):
        self.assertEqual(faults.kind_of("第一類觀察"), "fault")
        self.assertEqual(faults.kind_of("第二類推測或隱伏"), "fault_inferred")
        self.assertEqual(faults.name_of("大茅埔- 雙冬斷層"), "大茅埔-雙冬斷層")

    def test_other_layers_are_not_taken_for_the_faults(self):
        roads = layer([feature({"NAME": "國道一號"}, {"type": "LineString", "coordinates": [[121, 24], [121.1, 24.1]]})])
        points = layer([feature({"FAULT_NAME": "x", "PatternTyp": "觀察"}, {"type": "Point", "coordinates": [121, 24]})])
        for other in (roads, points, {"type": "FeatureCollection"}, [], "faults", {"features": "none"}):
            with self.subTest(other=other):
                self.assertFalse(faults.is_fault_layer(other))
                with self.assertRaises(faults.NotFaults):
                    faults.convert(other)

    def test_a_damaged_feature_is_refused_not_skipped(self):
        props = {"FAULT_NAME": "x斷層", "PatternTyp": "觀察"}
        for geometry in ({"type": "LineString", "coordinates": [[121, 24]]},
                         {"type": "LineString", "coordinates": [[121, "24"], [121, 24.1]]},
                         {"type": "LineString", "coordinates": [[float("nan"), 24], [121, 24.1]]},
                         {"type": "MultiLineString", "coordinates": None}):
            with self.subTest(geometry=geometry):
                with self.assertRaises(faults.NotFaults):
                    faults.convert(layer([*pf.FAULT_FEATURES, feature(props, geometry)]))

    def test_a_layer_in_metres_is_refused(self):
        # The same layer in TWD97 metres would be drawn nowhere near Taiwan.
        metres = feature({"FAULT_NAME": "x斷層", "PatternTyp": "觀察"},
                         {"type": "LineString", "coordinates": [[250000.0, 2650000.0], [250100.0, 2650100.0]]})
        with self.assertRaises(faults.NotFaults):
            faults.convert(layer([metres]))


class CommandLineTest(unittest.TestCase):
    def test_prep_writes_the_overlay_file(self):
        here = Path(tempfile.mkdtemp(prefix="chalkmap-faults-test-"))
        self.addCleanup(shutil.rmtree, here, ignore_errors=True)
        source = pf.fault_layer(here / "fault_4326_v2.json")
        done = subprocess.run([sys.executable, str(REPO / "prep" / "faults.py"), str(source), str(here / "out.geojson")],
                              capture_output=True, text=True, check=True)
        self.assertIn("3 features, 2 faults", done.stdout)
        written = (here / "out.geojson").read_text(encoding="utf-8")
        self.assertEqual(json.loads(written), faults.convert(json.loads(source.read_text(encoding="utf-8"))))
        self.assertNotIn('": ', written)                                     # compact, as it always was


if __name__ == "__main__":
    unittest.main()
