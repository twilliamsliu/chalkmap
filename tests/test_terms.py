"""The terms of use and the record of agreeing to them."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from editor import terms


class ReadTest(unittest.TestCase):
    def test_the_shipped_terms_say_their_version_and_have_text(self):
        version, text = terms.read()
        self.assertGreaterEqual(version, 1)
        self.assertNotIn("terms-version", text)
        self.assertIn("使用條款", text)

    def test_terms_with_no_version_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "terms.md"
            file.write_text("# 條款\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                terms.read(file)


class RecordTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp()) / "GeoTeacherMaps"         # not there yet: agreeing makes it

    def test_nothing_is_agreed_to_at_first(self):
        self.assertEqual(terms.status(self.folder, 1), {"version": 1, "accepted": False, "acceptedAt": None})

    def test_agreeing_keeps_when_which_version_and_a_copy(self):
        moment = datetime(2026, 11, 19, 9, 30, tzinfo=timezone.utc)
        self.assertEqual(terms.accept(self.folder, 1, "# 條款\n內容", "0.11.0", moment),
                         {"version": 1, "accepted": True, "acceptedAt": "2026-11-19T09:30:00+00:00"})
        record = json.loads((self.folder / terms.RECORD).read_text(encoding="utf-8"))
        self.assertEqual((record["termsVersion"], record["appVersion"]), (1, "0.11.0"))
        self.assertEqual((self.folder / record["copy"]).read_text(encoding="utf-8"), "# 條款\n內容")

    def test_new_terms_are_asked_for_again(self):
        terms.accept(self.folder, 1, "舊", "0.11.0")
        self.assertFalse(terms.status(self.folder, 2)["accepted"])
        self.assertTrue((self.folder / "terms-accepted-v1.md").exists())     # what was agreed to before is kept

    def test_a_record_that_cannot_be_read_counts_as_none(self):
        self.folder.mkdir(parents=True)
        for broken in ("{", "[]", '"x"', '{"termsVersion": "1"}'):
            (self.folder / terms.RECORD).write_text(broken, encoding="utf-8")
            self.assertFalse(terms.status(self.folder, 1)["accepted"], broken)


if __name__ == "__main__":
    unittest.main()
