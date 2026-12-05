import dataclasses
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from geomaps import faults, intake, packs
from tests import pack_files as pf


class Stop(Exception):
    """What a test's `step` raises to call a run off."""


def folder() -> Path:
    path = Path(tempfile.mkdtemp(prefix="chalkmap-packs-test-"))
    return path


class IntakeTest(unittest.TestCase):
    def setUp(self):
        self.here = folder()
        self.addCleanup(shutil.rmtree, self.here, ignore_errors=True)

    def found(self, path: Path) -> list:
        with intake.open_source(path) as source:
            return intake.recognise(source)

    def refused(self, path: Path) -> str:
        with self.assertRaises(intake.IntakeError) as caught:
            self.found(path)
        return str(caught.exception)

    def test_the_agencies_river_zip_is_recognised_by_what_is_in_it(self):
        # The zip's own name says nothing: a user may have renamed it, or the browser numbered it.
        river = pf.shapefile(self.here / "src", "riverpoly", "channels")
        zip_path = pf.zipped(river, self.here / "download (1).zip", inside="riverpoly")
        [found] = self.found(zip_path)
        self.assertEqual(found.kind, "channels")
        self.assertEqual(sorted(found.files), ["cpg", "dbf", "prj", "shp", "shx"])
        self.assertEqual(found.shapefile.fields, ("RIVER_NAME", "RIVER_CODE"))

    def test_an_unpacked_folder_is_read_like_the_zip(self):
        # Safari opens downloaded zips by itself: the user may only have the folder.
        pf.shapefile(self.here / "riverlin" / "riverlin", "riverlin", "tributaries")
        [found] = self.found(self.here / "riverlin")
        self.assertEqual(found.kind, "tributaries")

    def test_a_folder_with_both_rivers_gives_both(self):
        pf.shapefile(self.here / "both" / "riverpoly", "riverpoly", "channels")
        pf.shapefile(self.here / "both" / "riverlin", "riverlin", "tributaries")
        self.assertEqual(sorted(f.kind for f in self.found(self.here / "both")), ["channels", "tributaries"])

    def test_a_tif_brings_its_world_file(self):
        tif = pf.elevation_tif(self.here / "DEM.TIF")
        [found] = self.found(tif)
        self.assertEqual((found.kind, sorted(found.files)), ("elevation", ["source.tfw", "source.tif"]))

    def test_a_tif_without_its_world_file_says_so(self):
        tif = pf.elevation_tif(self.here / "dem.tif")
        tif.with_suffix(".tfw").unlink()
        self.assertIn(".tfw", self.refused(tif))

    def test_a_shapefile_with_a_part_missing_names_it(self):
        pf.shapefile(self.here / "river", "riverpoly", "channels", skip=(".dbf", ".prj"))
        message = self.refused(self.here / "river")
        self.assertIn(".dbf", message)
        self.assertIn(".prj", message)

    def test_one_file_of_a_shapefile_asks_for_the_whole(self):
        pf.shapefile(self.here / "river", "riverpoly", "channels")
        self.assertIn("整個資料夾", self.refused(self.here / "river" / "riverpoly.shp"))

    def test_a_damaged_zip_asks_for_a_new_download(self):
        zip_path = pf.zipped(pf.shapefile(self.here / "src", "riverpoly", "channels"), self.here / "riverpoly.zip")
        zip_path.write_bytes(zip_path.read_bytes()[:-60])          # the end of the zip, where its list is, is lost
        self.assertIn("重新下載", self.refused(zip_path))

    def test_a_zip_with_a_password_is_refused(self):
        zip_path = pf.encrypted(pf.zipped(pf.shapefile(self.here / "src", "riverpoly", "channels"), self.here / "r.zip"))
        self.assertIn("密碼", self.refused(zip_path))

    def test_the_mac_junk_in_a_zip_is_left_out(self):
        zip_path = pf.zipped(pf.shapefile(self.here / "src", "riverpoly", "channels"), self.here / "r.zip")
        with zipfile.ZipFile(zip_path, "a") as archive:
            archive.writestr("__MACOSX/._riverpoly.shp", b"junk")
            archive.writestr("._riverpoly.dbf", b"junk")
        [found] = self.found(zip_path)
        self.assertEqual(found.files["shp"].name, "riverpoly.shp")

    def test_too_many_files_are_refused_before_reading_them(self):
        with zipfile.ZipFile(self.here / "many.zip", "w") as archive:
            for n in range(intake.MAX_MEMBERS + 1):
                archive.writestr(f"f{n}.txt", "")
        self.assertIn("太多", self.refused(self.here / "many.zip"))

    def test_other_files_are_not_data(self):
        (self.here / "notes.pdf").write_bytes(b"%PDF")
        self.assertIn("不是能加裝的圖資", self.refused(self.here / "notes.pdf"))
        (self.here / "stuff").mkdir()
        (self.here / "stuff" / "readme.txt").write_text("hi")
        self.assertIn("認不出", self.refused(self.here / "stuff"))

    def test_the_platforms_list_of_addresses_is_told_for_what_it_is(self):
        # data.gov.tw offers the elevation model as a small CSV of its files' addresses, not the data.
        listing = self.here / "全臺灣20公尺網格數值地形模型DTM資料.csv"
        listing.write_text("\ufeff圖資名稱,製作說明,圖資類型,圖資坐標系統,年度,連結網址\n"
                           "不分幅_台灣20MDEM(2026),航空攝影測量,數值高程模型資料,TWD97,2026年,https://example.invalid/x.zip\n", encoding="utf-8")
        said = self.refused(listing)
        self.assertIn("下載清單", said)
        self.assertIn("不分幅", said)
        self.assertNotIn("example.invalid", said)                      # what a file says is never shown as an address to go to
        other = self.here / "towns.csv"
        other.write_text("鄉鎮,人口\n大安區,300000\n", encoding="utf-8")
        self.assertIn("不是能加裝的圖資", self.refused(other))

    def test_the_ministrys_map_sheets_are_told_apart_from_the_whole_island(self):
        (self.here / "sheets").mkdir()
        (self.here / "sheets" / "96232030dem.grd").write_bytes(b"x")
        self.assertIn("不分幅", self.refused(self.here / "sheets"))

    def test_two_elevation_models_at_once_are_refused(self):
        pf.elevation_tif(self.here / "two" / "a.tif")
        pf.elevation_tif(self.here / "two" / "b.tif")
        self.assertIn("2 個高程檔", self.refused(self.here / "two"))

    def test_a_missing_source_is_said(self):
        self.assertIn("找不到", self.refused(self.here / "gone.zip"))

    def test_a_shapefile_of_something_else_is_not_taken_for_rivers(self):
        pf.shapefile(self.here / "roads", "roads", "channels")
        (self.here / "roads" / "roads.dbf").write_bytes(pf.dbf([("ROAD", 10)], [["x"]]))
        self.assertIn("認不出", self.refused(self.here / "roads"))


class AddTest(unittest.TestCase):
    """Adding, with stand-ins that are 'known editions' only where a test says so."""

    def setUp(self):
        self.here = folder()
        self.packs = self.here / "packs"
        self.addCleanup(shutil.rmtree, self.here, ignore_errors=True)
        patcher = mock.patch.object(packs, "MAIN_ISLAND", pf.SMALL_ISLAND)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.steps = []

    def step(self, what: str) -> None:
        self.steps.append(what)

    def add(self, *sources, accept=True, step=None) -> packs.Outcome:
        return packs.add(list(sources), self.packs, step or self.step, "test", accept)

    def rivers(self, name: str = "src", **options) -> tuple:
        channels = pf.shapefile(self.here / name / "riverpoly", "riverpoly", "channels", **options)
        tributaries = pf.shapefile(self.here / name / "riverlin", "riverlin", "tributaries")
        return channels, tributaries

    def known(self, part_id: str, file: Path, edition: str):
        """Makes `file`'s checksum a known edition of the part for the rest of the test."""
        part = dataclasses.replace(packs.PARTS[part_id], known={packs.sha256_of(file): edition})
        for patcher in (mock.patch.dict(packs.PARTS, {part_id: part}), mock.patch.dict(packs.PART_OF_KIND, {part.kind: part})):
            patcher.start()
            self.addCleanup(patcher.stop)

    def leftovers(self) -> list:
        return [p.name for p in self.packs.iterdir() if p.name.startswith((packs.STAGING, packs.OLD))] if self.packs.exists() else []

    def test_both_river_parts_make_the_rivers_available(self):
        channels, tributaries = self.rivers()
        outcome = self.add(channels, tributaries)
        self.assertEqual([a["part"] for a in outcome.added], ["river-channels", "river-tributaries"])
        self.assertEqual(outcome.problems, [])
        self.assertTrue(packs.available(self.packs, "rivers"))
        names = sorted(p.name for p in (self.packs / "river-channels").iterdir())
        self.assertEqual(names, ["manifest.json", "riverpoly.cpg", "riverpoly.dbf", "riverpoly.prj", "riverpoly.shp", "riverpoly.shx"])
        self.assertEqual(self.leftovers(), [])

    def test_one_river_part_is_not_enough(self):
        channels, _ = self.rivers()
        self.add(channels)
        status = packs.pack_status(self.packs, "rivers")
        self.assertFalse(status["available"])
        self.assertEqual([p["state"] for p in status["parts"]], ["ok", "missing"])

    def test_the_files_are_kept_as_they_came(self):
        channels, _ = self.rivers()
        self.add(channels)
        for ext in ("shp", "dbf", "prj"):
            self.assertEqual((self.packs / "river-channels" / f"riverpoly.{ext}").read_bytes(), (channels / f"riverpoly.{ext}").read_bytes())

    def test_a_known_edition_is_credited_by_its_name(self):
        channels, tributaries = self.rivers()
        self.known("river-channels", channels / "riverpoly.shp", "2020 年 10 月檔")
        self.known("river-tributaries", tributaries / "riverlin.shp", "2020 年 10 月檔")
        outcome = self.add(channels, tributaries, accept=False)
        self.assertEqual([a["verified"] for a in outcome.added], [True, True])
        self.assertEqual(packs.source_line(self.packs, "rivers"), "河川：經濟部水利署（2020 年 10 月檔）")

    def test_an_unknown_edition_is_asked_about_first(self):
        channels, _ = self.rivers()
        outcome = self.add(channels, accept=False)
        self.assertEqual((outcome.added, len(outcome.unverified)), ([], 1))
        self.assertFalse((self.packs / "river-channels").exists())
        self.assertEqual(self.leftovers(), [])
        outcome = self.add(channels, accept=True)
        self.assertEqual(outcome.added[0]["verified"], False)
        manifest = packs.manifest_of(self.packs, "river-channels")
        self.assertFalse(manifest["verified"])
        self.assertRegex(manifest["edition"], r"^\d{4} 年 \d{1,2} 月檔$")       # the file's own date

    def test_the_same_edition_again_is_not_added_twice(self):
        channels, _ = self.rivers()
        self.add(channels)
        before = (self.packs / "river-channels" / packs.MANIFEST).read_text()
        outcome = self.add(channels)
        self.assertEqual((outcome.added, [a["part"] for a in outcome.already]), ([], ["river-channels"]))
        self.assertEqual((self.packs / "river-channels" / packs.MANIFEST).read_text(), before)

    def test_another_edition_takes_the_place_of_the_first(self):
        first, _ = self.rivers("one")
        second, _ = self.rivers("two", names=("濁水溪",))
        self.add(first)
        outcome = self.add(second)
        self.assertEqual(outcome.changed, ["river-channels"])
        self.assertEqual((self.packs / "river-channels" / "riverpoly.dbf").read_bytes(), (second / "riverpoly.dbf").read_bytes())
        self.assertEqual(self.leftovers(), [])

    def test_a_problem_with_one_source_does_not_stop_the_others(self):
        channels, tributaries = self.rivers()
        (self.here / "notes.txt").write_text("x")
        outcome = self.add(self.here / "notes.txt", channels, tributaries)
        self.assertEqual(len(outcome.added), 2)
        self.assertEqual([p["source"] for p in outcome.problems], ["notes.txt"])

    def test_the_same_part_twice_in_one_go_uses_the_first(self):
        first, _ = self.rivers("one")
        second, _ = self.rivers("two")
        outcome = self.add(first, second)
        self.assertEqual(len(outcome.added), 1)
        self.assertIn("兩份", outcome.problems[0]["error"])

    def test_rivers_in_another_coordinate_system_are_refused(self):
        channels, _ = self.rivers(prj=pf.LONLAT_PRJ)
        self.assertIn("TWD97", self.add(channels).problems[0]["error"])
        self.assertEqual(self.leftovers(), [])

    def test_rivers_far_from_taiwan_are_refused(self):
        channels, _ = self.rivers(bounds=(500000.0, 2000000.0, 600000.0, 2100000.0))
        with mock.patch.object(packs, "MAIN_ISLAND", pf.RIVER_BOUNDS):
            self.assertIn("範圍", self.add(channels).problems[0]["error"])

    def test_names_in_another_encoding_are_refused(self):
        channels, _ = self.rivers(cpg="BIG5")
        self.assertIn("BIG5".casefold(), self.add(channels).problems[0]["error"])

    def test_without_an_encoding_file_utf8_names_are_taken_and_said_so(self):
        channels, _ = self.rivers(cpg=None)
        self.assertEqual(self.add(channels).problems, [])
        self.assertEqual((self.packs / "river-channels" / "riverpoly.cpg").read_text(), "UTF-8")

    def test_without_an_encoding_file_other_names_are_refused(self):
        channels, _ = self.rivers(cpg=None, encoding="big5")
        self.assertIn("UTF-8", self.add(channels).problems[0]["error"])

    def test_the_elevation_model_is_converted(self):
        tif = pf.elevation_tif(self.here / "dem" / "DEMg_taiwan.tif")
        outcome = self.add(tif)
        self.assertEqual(outcome.problems, [])
        here = self.packs / "elevation"
        self.assertEqual(sorted(p.name for p in here.iterdir()), ["dem_20m.tfw", "dem_20m.tif", "manifest.json"])
        self.assertTrue(packs.available(self.packs, "elevation"))
        self.assertTrue(any(s.startswith("轉換") for s in self.steps))

    def test_a_run_called_off_after_one_source_says_what_it_had_added(self):
        channels, tributaries = self.rivers()
        reads = []
        def step(what: str) -> None:
            if what.startswith("讀取「"):        # a source opened; copying a part says "讀取河道 …"
                reads.append(what)
                if len(reads) == 2:
                    raise Stop()
        with self.assertRaises(Stop) as caught:
            self.add(channels, tributaries, step=step)
        self.assertEqual([a["part"] for a in caught.exception.partial.added], ["river-channels"])
        self.assertEqual(caught.exception.partial.changed, ["river-channels"])
        self.assertTrue((self.packs / "river-channels" / "manifest.json").exists())

    def test_an_elevation_model_with_an_infinite_height_is_added_with_it_missing(self):
        tif = pf.elevation_tif(self.here / "dem" / "dem.tif", [[float("inf"), 20.0, 30.0], [5.0, 6.0, 7.0], [1.0, 2.0, 3.0]])
        self.assertEqual(self.add(tif).problems, [])
        self.assertTrue(packs.available(self.packs, "elevation"))

    def test_arithmetic_trouble_converting_is_one_problem_not_a_failed_run(self):
        channels, _ = self.rivers()
        tif = pf.elevation_tif(self.here / "dem" / "dem.tif")
        with mock.patch.object(packs.elevation, "convert", side_effect=OverflowError("cannot convert float infinity to integer")):
            outcome = self.add(tif, channels)
        self.assertEqual(len(outcome.problems), 1)
        self.assertIn("高程檔", outcome.problems[0]["error"])
        self.assertFalse(packs.available(self.packs, "elevation"))
        self.assertEqual([a["part"] for a in outcome.added], ["river-channels"])

    def test_an_elevation_model_of_one_county_is_refused(self):
        tif = pf.elevation_tif(self.here / "dem" / "dem.tif")
        with mock.patch.object(packs, "MAIN_ISLAND", (250000.0, 2600000.0, 260000.0, 2700000.0)):
            self.assertIn("一部分", self.add(tif).problems[0]["error"])

    def test_an_elevation_model_in_another_layout_is_refused(self):
        tif = pf.elevation_tif(self.here / "dem" / "dem.tif", bits=16)
        self.assertIn("32 位元", self.add(tif).problems[0]["error"])

    def test_a_world_file_that_cannot_be_read_is_refused(self):
        tif = pf.elevation_tif(self.here / "dem" / "dem.tif")
        tif.with_suffix(".tfw").write_text("not numbers")
        self.assertIn(".tfw", self.add(tif).problems[0]["error"])

    def test_a_full_disk_is_said_before_anything_is_written(self):
        channels, _ = self.rivers()
        with mock.patch.object(packs, "_free_bytes", return_value=10):
            message = self.add(channels).problems[0]["error"]
        self.assertIn("磁碟空間不夠", message)
        self.assertFalse((self.packs / "river-channels").exists())

    def test_a_file_far_larger_than_the_agencys_is_refused(self):
        channels, _ = self.rivers()
        small = dataclasses.replace(packs.PARTS["river-channels"], limit=10)
        with mock.patch.dict(packs.PART_OF_KIND, {"channels": small}):
            self.assertIn("大很多", self.add(channels).problems[0]["error"])

    def test_calling_it_off_leaves_what_was_there(self):
        first, _ = self.rivers("one")
        second, _ = self.rivers("two", names=("濁水溪",))
        self.add(first)

        def stop_while_checking(what):
            if what.startswith("檢查"):
                raise Stop()
        with self.assertRaises(Stop):
            self.add(second, step=stop_while_checking)
        self.assertEqual((self.packs / "river-channels" / "riverpoly.dbf").read_bytes(), (first / "riverpoly.dbf").read_bytes())
        self.assertEqual(self.leftovers(), [])

    def test_calling_off_a_conversion_leaves_nothing_half_done(self):
        tif = pf.elevation_tif(self.here / "dem" / "dem.tif")

        def stop_converting(what):
            if what.startswith("轉換"):
                raise Stop()
        with self.assertRaises(Stop):
            self.add(tif, step=stop_converting)
        self.assertFalse((self.packs / "elevation").exists())
        self.assertEqual(self.leftovers(), [])

    def test_a_run_cut_short_is_tidied_up_next_time(self):
        channels, _ = self.rivers()
        self.add(channels)
        # Stopped between setting the old one aside and putting the new one in; and a staging folder left.
        (self.packs / "river-channels").rename(self.packs / f"{packs.OLD}river-channels")
        (self.packs / f"{packs.STAGING}elevation-x").mkdir()
        packs.tidy(self.packs)
        self.assertTrue(packs.available(self.packs, "rivers") or packs.part_status(self.packs, "river-channels")["state"] == "ok")
        self.assertEqual(self.leftovers(), [])

    def test_a_file_gone_or_changed_makes_the_part_broken(self):
        channels, tributaries = self.rivers()
        self.add(channels, tributaries)
        (self.packs / "river-tributaries" / "riverlin.shx").unlink()
        self.assertEqual(packs.part_status(self.packs, "river-tributaries")["state"], "broken")
        self.assertFalse(packs.available(self.packs, "rivers"))
        dbf = self.packs / "river-channels" / "riverpoly.dbf"
        dbf.write_bytes(dbf.read_bytes().replace("淡水河".encode(), "濁水溪".encode()))     # same size, other content
        self.assertEqual(packs.part_status(self.packs, "river-channels")["state"], "ok")    # not read again until verified
        self.assertFalse(packs.verify(self.packs, "river-channels"))
        self.assertEqual(packs.part_status(self.packs, "river-channels")["state"], "broken")

    def test_a_manifest_that_cannot_be_read_makes_the_part_broken(self):
        channels, _ = self.rivers()
        self.add(channels)
        (self.packs / "river-channels" / packs.MANIFEST).write_text("{not json")
        self.assertEqual(packs.part_status(self.packs, "river-channels")["state"], "broken")

    def test_a_broken_part_can_be_added_again(self):
        channels, _ = self.rivers()
        self.add(channels)
        (self.packs / "river-channels" / "riverpoly.shx").unlink()
        outcome = self.add(channels)
        self.assertEqual(outcome.changed, ["river-channels"])
        self.assertEqual(packs.part_status(self.packs, "river-channels")["state"], "ok")

    def test_removing_a_pack_removes_its_parts(self):
        channels, tributaries = self.rivers()
        self.add(channels, tributaries)
        self.assertEqual(packs.remove(self.packs, "rivers"), ["river-channels", "river-tributaries"])
        self.assertEqual(packs.pack_status(self.packs, "rivers")["parts"][0]["state"], "missing")
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(packs.remove(self.packs, "rivers"), [])


class WithheldTest(unittest.TestCase):
    """The active faults are withheld in this version: their layer file is not taken, and faults added before are not drawn."""

    setUp = AddTest.setUp
    step = AddTest.step
    add = AddTest.add

    def test_the_layer_file_is_refused_and_nothing_added(self):
        outcome = self.add(pf.fault_layer(self.here / "fault_4326_v2.json"))
        self.assertEqual(outcome.added, [])
        self.assertEqual([p["error"] for p in outcome.problems], ["這個版本不提供活動斷層的圖資，沒有加裝。"])
        self.assertFalse((self.packs / "faults").exists())

    def test_faults_added_before_are_not_available_nor_drawn(self):
        with mock.patch.object(packs, "WITHHELD_PACKS", ()):
            self.add(pf.fault_layer(self.here / "fault_4326_v2.json"))
            self.assertTrue(packs.available(self.packs, "faults"))
        self.assertFalse(packs.available(self.packs, "faults"))
        status = packs.pack_status(self.packs, "faults")
        self.assertEqual((status["offered"], status["available"], status["parts"][0]["state"]), (False, False, "ok"))
        drawn, missing = packs.drawable({"base": "taiwan", "overlays": ["fault", "freeway"], "contours": {"show": False},
                                         "relief": {"show": False}, "rivers": {"show": False}}, self.packs)
        self.assertEqual((drawn["overlays"], missing), (["freeway"], ["faults"]))

    def test_they_can_still_be_removed(self):
        with mock.patch.object(packs, "WITHHELD_PACKS", ()):
            self.add(pf.fault_layer(self.here / "fault_4326_v2.json"))
        self.assertEqual(packs.remove(self.packs, "faults"), ["faults"])

    def test_the_others_are_offered(self):
        self.assertEqual([p for p in packs.PACKS if packs.pack_status(self.here, p)["offered"]], ["elevation", "rivers"])


class FaultsTest(unittest.TestCase):
    """The active faults: the agency's layer file, given bare or in a zip, made into the overlay's file. Withheld
    in this version (WithheldTest); what reads them is kept for the day they are offered, and tested as if they were."""

    def setUp(self):
        AddTest.setUp(self)
        patcher = mock.patch.object(packs, "WITHHELD_PACKS", ())
        patcher.start()
        self.addCleanup(patcher.stop)

    step = AddTest.step
    add = AddTest.add
    known = AddTest.known
    leftovers = AddTest.leftovers

    def found(self, path: Path) -> list:
        with intake.open_source(path) as source:
            return intake.recognise(source)

    def refused(self, path: Path) -> str:
        with self.assertRaises(intake.IntakeError) as caught:
            self.found(path)
        return str(caught.exception)

    def test_the_layer_file_is_recognised_by_what_is_in_it(self):
        [found] = self.found(pf.fault_layer(self.here / "download.json"))
        self.assertEqual((found.kind, list(found.files)), ("faults", ["source.json"]))

    def test_the_layer_file_added_bare_is_converted_into_the_pack(self):
        source = pf.fault_layer(self.here / "fault_4326_v2.json")
        outcome = self.add(source)
        self.assertEqual((outcome.problems, [a["part"] for a in outcome.added]), ([], ["faults"]))
        here = self.packs / "faults"
        self.assertEqual(sorted(p.name for p in here.iterdir()), ["fault_lines.geojson", "manifest.json"])
        written = json.loads((here / "fault_lines.geojson").read_text(encoding="utf-8"))
        self.assertEqual(written, faults.convert(json.loads(source.read_text(encoding="utf-8"))))
        self.assertTrue(packs.available(self.packs, "faults"))
        self.assertEqual(packs.manifest_of(self.packs, "faults")["source"]["sha256"], packs.sha256_of(source))
        self.assertEqual(self.leftovers(), [])

    def test_the_layer_file_in_a_zip_is_added_the_same(self):
        source = pf.fault_layer(self.here / "src" / "fault_4326_v2.json")
        zip_path = pf.zipped(source.parent, self.here / "faults.zip", inside="fault")
        self.assertEqual([a["part"] for a in self.add(zip_path).added], ["faults"])

    def test_the_known_edition_is_credited_as_the_2021_map(self):
        source = pf.fault_layer(self.here / "fault_4326_v2.json")
        self.assertEqual(list(packs.PARTS["faults"].known.values()), ["2021 年版"])
        self.known("faults", source, "2021 年版")
        outcome = self.add(source, accept=False)
        self.assertEqual(outcome.added[0]["verified"], True)
        self.assertEqual(packs.source_line(self.packs, "faults"), "活動斷層：經濟部地質調查及礦業管理中心 臺灣活動斷層 GIS 查詢系統（2021 年版）")

    def test_another_edition_is_asked_about_first(self):
        outcome = self.add(pf.fault_layer(self.here / "fault_4326_v2.json"), accept=False)
        self.assertEqual((outcome.added, [u["part"] for u in outcome.unverified]), ([], ["faults"]))
        self.assertFalse((self.packs / "faults").exists())

    def test_another_geojson_is_refused_saying_which_file_is_wanted(self):
        roads = pf.fault_layer(self.here / "roads.geojson", [{"type": "Feature", "properties": {"NAME": "國道一號"},
                                                               "geometry": {"type": "LineString", "coordinates": [[121, 24], [121.1, 24.1]]}}])
        message = self.refused(roads)
        self.assertIn("不是活動斷層的圖層檔", message)
        self.assertIn("fault_4326_v2.json", message)
        self.assertIn("不是活動斷層", self.add(roads).problems[0]["error"])

    def test_a_layer_file_cut_short_asks_for_it_again(self):
        source = pf.fault_layer(self.here / "fault_4326_v2.json")
        source.write_bytes(source.read_bytes()[:200])
        self.assertIn("重新取得", self.refused(source))

    def test_a_layer_in_metres_is_refused_and_nothing_added(self):
        metres = [{**f, "geometry": {"type": "LineString", "coordinates": [[250000.0, 2650000.0], [250100.0, 2650100.0]]}}
                  for f in pf.FAULT_FEATURES]
        outcome = self.add(pf.fault_layer(self.here / "fault_4326_v2.json", metres))
        self.assertIn("經緯度", outcome.problems[0]["error"])
        self.assertFalse((self.packs / "faults").exists())
        self.assertEqual(self.leftovers(), [])

    def test_a_file_too_large_is_not_read(self):
        source = pf.fault_layer(self.here / "fault_4326_v2.json")
        with mock.patch.object(intake, "GEOJSON_LIMIT", 100):
            self.assertIn("太大", self.refused(source))

    def test_a_json_beside_the_rivers_is_left_alone(self):
        river = pf.shapefile(self.here / "src", "riverpoly", "channels")
        (river / "metadata.json").write_text('{"title": "河川河道"}', encoding="utf-8")
        self.assertEqual([f.kind for f in self.found(river)], ["channels"])

    def test_removing_the_faults_removes_their_file(self):
        self.add(pf.fault_layer(self.here / "fault_4326_v2.json"))
        self.assertEqual(packs.remove(self.packs, "faults"), ["faults"])
        self.assertFalse(packs.available(self.packs, "faults"))


class OverlayPackTest(unittest.TestCase):
    """The fault overlays need the faults, as the contours need the elevation model."""

    def recipe(self, *overlays) -> dict:
        return {"base": "taiwan", "contours": {"show": False}, "rivers": {"show": False}, "overlays": list(overlays)}

    def test_the_faults_are_needed_by_the_fault_overlay_only(self):
        self.assertEqual(packs.needs(self.recipe("fault", "highway")), ["faults"])
        self.assertEqual(packs.needs(self.recipe("highway")), [])
        self.assertEqual(packs.needs({**self.recipe("fault"), "base": "world"}), [])

    def test_without_the_faults_the_overlay_is_left_out_of_the_drawing_only(self):
        empty = folder()
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        recipe = self.recipe("fault", "highway")
        drawn, missing = packs.drawable(recipe, empty)
        self.assertEqual((drawn["overlays"], missing), (["highway"], ["faults"]))
        self.assertEqual(recipe["overlays"], ["fault", "highway"])             # what the user asked for is kept

    def test_every_overlay_drawn_from_a_pack_is_named_here(self):
        from geomaps import catalog
        named = dict(packs.OVERLAY_PACKS)
        for overlay in catalog.OVERLAYS:
            owner = next((key for key in named if key == overlay.key or overlay.key in catalog.OVERLAY_OF[key].also), None)
            self.assertEqual(overlay.pack, named.get(owner, ""), overlay.key)


class CarriedTest(unittest.TestCase):
    """The rivers as the application carries them: in a folder of its own, read-only, beside the user's."""

    def setUp(self):
        self.here = folder()
        self.addCleanup(shutil.rmtree, self.here, ignore_errors=True)
        self.packs, self.carried = self.here / "packs", self.here / "carried"
        channels = pf.shapefile(self.here / "src" / "riverpoly", "riverpoly", "channels")
        tributaries = pf.shapefile(self.here / "src" / "riverlin", "riverlin", "tributaries")
        self.sources = [channels, tributaries]
        packs.add(self.sources, self.carried, lambda what: None, "build", True)     # as the build puts them in

    def test_the_rivers_carried_are_available_with_nothing_added(self):
        status = packs.pack_status(self.packs, "rivers", self.carried)
        self.assertTrue(status["available"])
        self.assertTrue(status["carried"])
        self.assertTrue(all(part["state"] == "ok" and part["carried"] for part in status["parts"]))
        self.assertTrue(packs.available(self.packs, "rivers", self.carried))
        self.assertFalse(packs.pack_status(self.packs, "elevation", self.carried)["carried"])
        self.assertFalse(packs.available(self.packs, "elevation", self.carried))

    def test_without_a_carried_folder_nothing_is_carried(self):
        self.assertFalse(packs.pack_status(self.packs, "rivers")["carried"])
        self.assertFalse(packs.available(self.packs, "rivers"))

    def test_a_map_with_rivers_draws_them_and_credits_the_carried_files(self):
        recipe = {"base": "taiwan", "rivers": {"show": True}, "contours": {"show": False}}
        drawn, missing = packs.drawable(recipe, self.packs, self.carried)
        self.assertEqual((drawn["rivers"]["show"], missing), (True, []))
        self.assertTrue(packs.source_line(self.packs, "rivers", self.carried).startswith("河川：經濟部水利署（"))
        self.assertEqual([p["id"] for p in packs.statuses(self.packs, self.carried)], ["elevation", "rivers", "faults"])

    def rivers(self) -> dict:
        return packs.pack_status(self.packs, "rivers", self.carried)

    def test_removing_the_carried_rivers_sets_them_aside_and_leaves_the_application_alone(self):
        changed = packs.remove(self.packs, "rivers", self.carried)
        self.assertEqual(sorted(changed), ["river-channels", "river-tributaries"])     # prepared from them: forgotten
        status = self.rivers()
        self.assertEqual((status["available"], status["carried"], status["setAside"], status["comesWith"]), (False, False, True, True))
        self.assertTrue(all(part["state"] == "missing" for part in status["parts"]))
        self.assertFalse(packs.available(self.packs, "rivers", self.carried))
        self.assertTrue((self.carried / "river-channels" / "riverpoly.shp").exists())
        self.assertEqual(packs.remove(self.packs, "rivers", self.carried), [])       # twice is once

    def test_rivers_added_again_after_removing_are_the_users_own(self):
        packs.remove(self.packs, "rivers", self.carried)
        outcome = packs.add(self.sources, self.packs, lambda what: None, "test", True, self.carried)
        self.assertEqual(len(outcome.added), 2, outcome.problems)
        status = self.rivers()
        self.assertEqual((status["available"], status["carried"], status["own"]), (True, False, True))
        self.assertEqual(packs.shelf_of(self.packs, "river-channels", self.carried), self.packs)

    def test_rivers_the_user_adds_are_read_before_the_carried(self):
        packs.add(self.sources, self.packs, lambda what: None, "test", True, self.carried)
        status = self.rivers()
        self.assertEqual((status["available"], status["carried"], status["own"], status["setAside"]), (True, False, True, False))

    def test_restoring_goes_back_to_the_carried_rivers(self):
        packs.add(self.sources, self.packs, lambda what: None, "test", True, self.carried)
        packs.remove(self.packs, "rivers", self.carried)
        self.assertEqual(sorted(packs.restore(self.packs, "rivers", self.carried)), ["river-channels", "river-tributaries"])
        status = self.rivers()
        self.assertEqual((status["available"], status["carried"], status["own"], status["setAside"]), (True, True, False, False))
        self.assertFalse((self.packs / "river-channels").exists())

    def test_a_pack_not_carried_has_nothing_to_restore(self):
        with self.assertRaises(intake.IntakeError):
            packs.restore(self.packs, "elevation", self.carried)


class DamagedAndOddTest(unittest.TestCase):
    """What a damaged download, an odd folder or a hostile archive does: always a message, never a fault."""

    setUp = AddTest.setUp
    step = AddTest.step
    add = AddTest.add
    rivers = AddTest.rivers
    leftovers = AddTest.leftovers

    def test_a_damaged_compressed_stream_is_a_message(self):
        river = pf.shapefile(self.here / "src", "riverpoly", "channels")
        zip_path = pf.zipped(river, self.here / "r.zip")
        data = bytearray(zip_path.read_bytes())
        at = data.find(b"PK\x03\x04") + 30 + len("riverpoly.cpg")          # the first file's compressed bytes
        data[at:at + 8] = b"\xff" * 8
        zip_path.write_bytes(bytes(data))
        outcome = self.add(zip_path)
        self.assertEqual(len(outcome.problems), 1)
        self.assertEqual(self.leftovers(), [])

    def test_a_compression_the_program_cannot_read_is_a_message(self):
        channels, _ = self.rivers()
        real = intake.Member

        def refusing(*args, **kwargs):
            member = real(*args, **kwargs)
            def cannot():
                raise NotImplementedError("compression type 9 (deflate64)")
            return real(member.name, member.size, member.date, cannot) if member.name.endswith(".prj") else member
        with mock.patch.object(intake, "Member", refusing):
            outcome = self.add(channels)
        self.assertIn("壓縮方式", outcome.problems[0]["error"])

    def test_an_elevation_header_with_impossible_sizes_is_refused_quickly(self):
        import struct as packing
        tif = pf.elevation_tif(self.here / "dem" / "dem.tif")
        data = bytearray(tif.read_bytes())
        directory = packing.unpack("<I", data[4:8])[0]
        entries = packing.unpack("<H", data[directory:directory + 2])[0]
        for n in range(entries):
            at = directory + 2 + 12 * n
            if packing.unpack("<H", data[at:at + 2])[0] == 257:            # the height: four billion rows
                data[at + 8:at + 12] = packing.pack("<I", 0xFFFFFFF0)
        tif.write_bytes(bytes(data))
        self.assertIn("32 位元", self.add(tif).problems[0]["error"])

    def test_a_world_file_of_nonsense_numbers_is_refused(self):
        for text in ("20\n0\n0\n-20\nnan\n2700000\n", "20\n0\n0\n-20\ninf\n2700000\n", "20\n0\n0\n-20\n250000\n"):
            with self.subTest(text):
                tif = pf.elevation_tif(self.here / "dem" / "dem.tif")
                tif.with_suffix(".tfw").write_text(text)
                self.assertIn(".tfw", self.add(tif).problems[0]["error"])

    def test_an_oversized_text_file_is_refused(self):
        channels, _ = self.rivers()
        (channels / "riverpoly.prj").write_text(pf.TM2_PRJ + " " * (2 << 20))
        self.assertIn("大得不正常", self.add(channels).problems[0]["error"])

    def test_a_bad_first_copy_does_not_turn_away_a_good_second(self):
        bad, _ = self.rivers("bad", prj=pf.LONLAT_PRJ)
        good, _ = self.rivers("good")
        outcome = self.add(bad, good)
        self.assertEqual([a["part"] for a in outcome.added], ["river-channels"])
        self.assertEqual(len(outcome.problems), 1)

    def test_a_part_given_twice_leaves_the_rest_of_its_source(self):
        first, _ = self.rivers("one")
        pf.shapefile(self.here / "both" / "riverpoly", "riverpoly", "channels", names=("濁水溪",))
        pf.shapefile(self.here / "both" / "riverlin", "riverlin", "tributaries")
        outcome = self.add(first, self.here / "both")
        self.assertEqual(sorted(a["part"] for a in outcome.added), ["river-channels", "river-tributaries"])

    def test_the_old_part_comes_back_if_the_new_cannot_be_put_in(self):
        first, _ = self.rivers("one")
        second, _ = self.rivers("two", names=("濁水溪",))
        self.add(first)
        real = Path.rename

        def failing(self_path, target):
            if self_path.name.startswith(packs.STAGING):
                raise OSError(30, "Read-only file system")
            return real(self_path, target)
        with mock.patch.object(Path, "rename", failing):
            outcome = self.add(second)
        self.assertEqual(len(outcome.problems), 1)
        self.assertEqual((self.packs / "river-channels" / "riverpoly.dbf").read_bytes(), (first / "riverpoly.dbf").read_bytes())
        self.assertEqual(self.leftovers(), [])

    def test_the_older_taiwan_datum_is_refused(self):
        channels, _ = self.rivers(prj=pf.TM2_PRJ.replace("TWD97", "TWD67").replace("TWD_1997", "TWD_1967"))
        self.assertIn("TWD97", self.add(channels).problems[0]["error"])

    def test_big5_names_after_many_plain_rows_are_found(self):
        names = ("A",) * 600 + ("淡水河",)
        channels, _ = self.rivers(cpg=None, encoding="big5", names=names)
        self.assertIn("UTF-8", self.add(channels).problems[0]["error"])

    def test_a_name_cut_short_mid_character_is_not_taken_for_big5(self):
        channels, _ = self.rivers(cpg=None, names=("淡" * 15,))          # 45 bytes in a 44-byte column
        self.assertEqual(self.add(channels).problems, [])

    def test_a_truncated_shape_file_is_refused(self):
        channels, _ = self.rivers()
        shp = channels / "riverpoly.shp"
        shp.write_bytes(shp.read_bytes() + b"\0" * 10)                 # the size its header gives is not the file's
        self.assertIn("不完整", self.add(channels).problems[0]["error"])
        shp.write_bytes(shp.read_bytes()[:50])                          # cut inside the header
        self.assertIn("重新下載", self.add(channels).problems[0]["error"])

    def test_unrelated_files_beside_the_rivers_are_left_alone(self):
        channels, tributaries = self.rivers()
        (channels / "other.dbf").write_bytes(pf.dbf([("X", 5)], [["a"]]))     # no .shp: cannot be told, and not needed
        pf.elevation_tif(channels / "photo.tif").with_suffix(".tfw").unlink()
        outcome = self.add(channels, tributaries)
        self.assertEqual((len(outcome.added), outcome.problems), (2, []))

    def test_a_link_in_a_folder_is_not_followed(self):
        channels, _ = self.rivers()
        (channels / "riverpoly.prj").rename(self.here / "elsewhere.prj")
        (channels / "riverpoly.prj").symlink_to(self.here / "elsewhere.prj")
        self.assertIn(".prj", self.add(channels).problems[0]["error"])

    def test_another_copy_adding_at_the_same_time_is_waited_for(self):
        import fcntl
        channels, _ = self.rivers()
        self.packs.mkdir(parents=True, exist_ok=True)
        with open(self.packs / packs.LOCK, "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            outcome = self.add(channels)
            with self.assertRaises(packs.Busy):
                packs.remove(self.packs, "rivers")
        self.assertIn("另一個", outcome.problems[0]["error"])
        self.assertEqual(self.add(channels).problems, [])

    def test_a_zip_without_dates_is_not_credited_to_1980(self):
        river = pf.shapefile(self.here / "src", "riverpoly", "channels")
        zip_path = self.here / "r.zip"
        with zipfile.ZipFile(zip_path, "w") as archive:
            for file in sorted(river.iterdir()):
                archive.writestr(zipfile.ZipInfo(file.name, (1980, 1, 1, 0, 0, 0)), file.read_bytes())
        self.add(zip_path)
        self.assertEqual(packs.manifest_of(self.packs, "river-channels")["edition"], "版次不明")


class StatusTest(unittest.TestCase):
    def setUp(self):
        self.packs = folder()
        self.addCleanup(shutil.rmtree, self.packs, ignore_errors=True)

    def manifest(self, part_id: str, edition: str) -> None:
        here = self.packs / part_id
        here.mkdir()
        files = {}
        for name in packs.PARTS[part_id].files:
            (here / name).write_bytes(b"x")
            files[name] = {"size": 1, "sha256": packs.sha256_of(here / name)}
        (here / packs.MANIFEST).write_text(json.dumps({"format": packs.FORMAT, "part": part_id, "edition": edition,
                                                        "verified": True, "source": {}, "files": files}))

    def test_nothing_added(self):
        self.assertEqual([s["available"] for s in packs.statuses(self.packs)], [False, False, False])
        self.assertEqual(packs.source_line(self.packs, "elevation"), "高程：內政部地政司 20 公尺網格數值地形模型（2026 年版）")

    def test_where_to_download_is_told_for_every_part(self):
        for status in packs.statuses(self.packs):
            for part in status["parts"]:
                self.assertTrue(part["dataset"] and part["agency"] and part["download"])
                # A data set not on data.gov.tw has no number, and says why it is the user's to add.
                self.assertTrue(part["number"].isdigit() or part["note"], part["id"])

    def test_no_address_is_given_for_any_part(self):
        # The user looks the data set up by its name: the program shows no link to follow.
        for part in packs.PARTS.values():
            for words in (part.dataset, part.download, part.agency, part.note):
                self.assertNotRegex(words, r"https?:|www\.|\.gov\.tw", part.id)

    def test_the_source_line_names_the_edition_added(self):
        self.manifest("elevation", "2027 年版")
        self.assertEqual(packs.source_line(self.packs, "elevation"), "高程：內政部地政司 20 公尺網格數值地形模型（2027 年版）")

    def test_river_parts_of_different_dates_are_both_credited(self):
        self.manifest("river-channels", "2020 年 10 月檔")
        self.manifest("river-tributaries", "2025 年 3 月檔")
        self.assertEqual(packs.source_line(self.packs, "rivers"), "河川：經濟部水利署（河道 2020 年 10 月檔、支流 2025 年 3 月檔）")

    def test_a_layer_without_its_data_is_left_out_of_the_drawing_only(self):
        recipe = {"base": "taiwan", "contours": {"show": True, "interval": 0}, "rivers": {"show": True}}
        self.manifest("elevation", "2026 年版")
        drawn, missing = packs.drawable(recipe, self.packs)
        self.assertEqual(missing, ["rivers"])
        self.assertEqual((drawn["contours"]["show"], drawn["rivers"]["show"]), (True, False))
        self.assertTrue(recipe["rivers"]["show"])                     # what the user asked for is kept

    def test_a_world_map_needs_nothing(self):
        self.assertEqual(packs.needs({"base": "world", "contours": {"show": True}, "rivers": {"show": True}}), [])


if __name__ == "__main__":
    unittest.main()


class DirectAddressTest(unittest.TestCase):
    def test_the_elevation_model_has_its_files_address_to_copy(self):
        status = packs.part_status(folder(), "elevation")
        self.assertTrue(status["direct"].startswith("https://www.tgos.tw/"))
        self.assertIn("不分幅", status["direct"])
        self.assertTrue(status["direct"].endswith(".zip"))
        self.assertEqual(status["directEdition"], "2026 年版")

    def test_the_rivers_have_none(self):
        self.assertEqual(packs.part_status(folder(), "river-channels")["direct"], "")
