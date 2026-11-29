import tempfile
import unittest
import zipfile
from pathlib import Path

from geomaps import userdata

POINT = {"type": "Feature", "properties": {"名稱": "學校", "deep": {"a": 1}}, "geometry": {"type": "Point", "coordinates": [121.5, 25.0]}}


def layer(**changes) -> dict:
    return {"id": "a1", "name": "學校", "shape": "point", "fields": ["名稱"],
            "geojson": {"type": "FeatureCollection", "features": [POINT]}, **changes}


class ReadTest(unittest.TestCase):
    def read(self, name: str, data: bytes):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.write_bytes(data)
            return userdata.read(path, name)

    def test_a_kml_with_points_and_a_line_is_two_layers(self):
        kml = (b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
               b'<Placemark><name>A</name><Point><coordinates>121.5,25.0</coordinates></Point></Placemark>'
               b'<Placemark><name>B</name><LineString><coordinates>121.5,25.0 121.6,25.1</coordinates></LineString></Placemark>'
               b'</Document></kml>')
        layers = self.read("trip.kml", kml)
        self.assertEqual([(l["name"], l["shape"]) for l in layers], [("trip（點）", "point"), ("trip（線）", "line")])
        self.assertEqual(layers[0]["fields"], ["名稱"])

    def test_a_document_type_is_refused_before_anything_is_read(self):
        bomb = b'<?xml version="1.0"?><!DOCTYPE k [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;">]><kml><Placemark><name>&b;</name></Placemark></kml>'
        with self.assertRaises(userdata.DataError):
            self.read("bomb.kml", bomb)
        with self.assertRaises(userdata.DataError):
            self.read("bomb.gpx", bomb)

    def test_a_document_type_is_refused_in_whatever_encoding_it_is_written(self):
        # `<!DOCTYPE` written in UTF-16 is not those bytes: the refusal must not depend on how the file is encoded.
        kml_bomb = ('<?xml version="1.0" encoding="{}"?><!DOCTYPE k [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;">]>'
                    '<kml><Placemark><name>&b;</name><Point><coordinates>121.5,25.0</coordinates></Point></Placemark></kml>')
        gpx_bomb = ('<?xml version="1.0" encoding="{}"?><!DOCTYPE g [<!ENTITY a "aaaaaaaaaa">]>'
                    '<gpx><wpt lat="25.0" lon="121.5"><name>&a;</name></wpt></gpx>')
        entity_only = '<?xml version="1.0" encoding="{}"?><!DOCTYPE k SYSTEM "http://example.invalid/k.dtd"><kml></kml>'
        written = [("UTF-16", "utf-16"), ("UTF-16", "utf-16-le"), ("UTF-16", "utf-16-be"), ("UTF-8", "utf-8"),
                   ("UTF-8", "utf-8-sig"), ("ISO-8859-1", "latin-1")]
        for declared, codec in written:
            for name, text in (("bomb.kml", kml_bomb), ("bomb.gpx", gpx_bomb), ("system.kml", entity_only)):
                data = text.format(declared).encode(codec)
                with self.subTest(name=name, codec=codec), self.assertRaises(userdata.DataError) as caught:
                    self.read(name, data)
                self.assertIn("DOCTYPE", str(caught.exception))

    def test_a_kml_in_utf_16_without_a_document_type_is_read(self):
        kml = ('<?xml version="1.0" encoding="UTF-16"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
               '<Placemark><name>學校</name><Point><coordinates>121.5,25.0</coordinates></Point></Placemark></Document></kml>')
        layers = self.read("utf16.kml", kml.encode("utf-16"))
        self.assertEqual([(l["name"], l["shape"]) for l in layers], [("utf16", "point")])
        gpx = '<?xml version="1.0" encoding="UTF-16"?><gpx><wpt lat="25.0" lon="121.5"><name>站</name></wpt></gpx>'
        self.assertEqual([l["shape"] for l in self.read("utf16.gpx", gpx.encode("utf-16"))], ["point"])

    def test_a_kmz_whose_kml_unpacks_too_large_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "big.kmz"
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("doc.kml", b"<kml>" + b" " * (userdata.kml.MOST_BYTES + 10) + b"</kml>")
            with self.assertRaises(userdata.DataError):
                userdata.read(path, "big.kmz")

    def test_a_table_of_places_in_degrees_or_tm2_metres(self):
        layers = self.read("places.csv", "名稱,經度,緯度\n甲,121.5,25.0\n乙,250000,2600000\n丙,x,y\n".encode())
        coordinates = [f["geometry"]["coordinates"] for f in layers[0]["geojson"]["features"]]
        self.assertEqual(len(coordinates), 2)
        self.assertAlmostEqual(coordinates[1][0], 121.0, places=2)          # 250000 m east is the central meridian

    def test_a_table_without_coordinates_says_so(self):
        with self.assertRaises(userdata.DataError):
            self.read("names.csv", "名稱,人數\n甲,3\n".encode())


class NormalizeTest(unittest.TestCase):
    def test_a_layer_is_kept_with_only_plain_properties(self):
        kept = userdata.normalize([layer()])[0]
        self.assertEqual(kept["geojson"]["features"][0]["properties"], {"名稱": "學校"})

    def test_malformed_layers_are_refused_with_a_reason_not_a_crash(self):
        cases = [
            {"geojson": {"type": "FeatureCollection", "features": [{**POINT, "geometry": {"type": ["Point"], "coordinates": [1, 2]}}]}},
            {"fields": 5, "labels": "x"},
            {"geojson": {"type": "FeatureCollection", "features": [{**POINT, "geometry": {"type": "Point", "coordinates": []}}]}},
            {"shape": "area", "geojson": {"type": "FeatureCollection", "features": [{**POINT, "geometry": {"type": "Polygon", "coordinates": [1, 2]}}]}},
        ]
        deep = [121.5, 25.0]
        for _ in range(2000):
            deep = [deep]
        cases.append({"shape": "area", "geojson": {"type": "FeatureCollection", "features": [{**POINT, "geometry": {"type": "Polygon", "coordinates": deep}}]}})
        for changes in cases:
            try:
                userdata.normalize([layer(**changes)])
            except userdata.DataError:
                continue
            self.assertIn("fields", changes, changes)            # a field list that is no list is only left out
        self.assertEqual(userdata.normalize([layer(fields=5)])[0]["fields"], [])

    def test_the_layers_together_are_limited(self):
        many = {"type": "FeatureCollection", "features": [{**POINT, "geometry": {"type": "MultiPoint", "coordinates": [[121.5, 25.0]] * 100_000}}]}
        layers = [layer(id=f"a{n}", geojson=many) for n in range(6)]
        with self.assertRaises(userdata.DataError):
            userdata.normalize(layers)


if __name__ == "__main__":
    unittest.main()
