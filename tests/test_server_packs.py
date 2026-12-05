"""The server's part in adding data sets: asked as the page asks, with a packs folder of the test's own."""
from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from editor import host, server
from geomaps import packs, paths
from tests import pack_files as pf

SERVER = Path(server.__file__)


class PacksServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.here = Path(tempfile.mkdtemp(prefix="chalkmap-server-packs-"))
        cls.packs = cls.here / "packs"
        (cls.packs / ".staging-elevation-left").mkdir(parents=True)        # what a run cut short left behind
        cls.process = subprocess.Popen([sys.executable, str(SERVER), "--hosted"], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       env={**os.environ, paths.STATE_VARIABLE: str(cls.here / "state"),
                                            paths.PACKS_VARIABLE: str(cls.packs), paths.CACHE_VARIABLE: str(cls.here / "cache")})
        cls.port, cls.token = host.heard(cls.process.stdout.readline().decode())
        cls.channels = pf.shapefile(cls.here / "src" / "riverpoly", "riverpoly", "channels")
        cls.tributaries = pf.shapefile(cls.here / "src" / "riverlin", "riverlin", "tributaries")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.process.kill()
        cls.process.wait()
        for stream in (cls.process.stdin, cls.process.stdout):
            stream.close()
        shutil.rmtree(cls.here, ignore_errors=True)

    def ask(self, method: str, path: str, payload: dict | None = None, origin: str | None = None) -> tuple:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        self.addCleanup(connection.close)
        headers = {"Host": f"127.0.0.1:{self.port}", "Origin": origin or f"http://127.0.0.1:{self.port}",
                   "Content-Type": "application/json", host.TOKEN_HEADER: self.token}
        body = json.dumps(payload).encode() if payload is not None else None
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, json.loads(response.read() or b"{}")

    def available(self, report: dict) -> dict:
        return {p["id"]: p["available"] for p in report["packs"]}

    def add(self, *sources, accept=False) -> tuple:
        return self.ask("POST", "/api/packs/add", {"job": "add-test", "paths": [str(s) for s in sources], "accept": accept})

    def test_1_nothing_is_added_at_first_and_leftovers_are_cleared(self) -> None:
        status, report = self.ask("GET", "/api/packs")
        self.assertEqual((status, self.available(report)), (200, {"elevation": False, "rivers": False, "faults": False}))
        self.assertEqual([p.name for p in self.packs.iterdir() if p.name != ".lock"], [])
        status, options = self.ask("GET", "/api/options")
        self.assertTrue(options["canAddData"])
        self.assertEqual(self.available(options), {"elevation": False, "rivers": False, "faults": False})
        self.assertEqual({t["id"]: t["needs"] for t in options["templates"]}["region"], ["elevation", "rivers"])

    def test_2_a_template_without_its_data_has_no_picture(self) -> None:
        status, answer = self.ask("GET", "/api/thumbnail/rivers")
        self.assertEqual((status, answer.get("needsPacks")), (404, True))

    def test_3_an_unknown_edition_is_asked_about_then_added(self) -> None:
        status, answer = self.add(self.channels, self.tributaries)
        self.assertEqual((status, len(answer["unverified"]), answer["added"]), (200, 2, []))
        status, answer = self.add(self.channels, self.tributaries, accept=True)
        self.assertEqual((status, [a["part"] for a in answer["added"]]), (200, ["river-channels", "river-tributaries"]))
        self.assertEqual(self.available(answer), {"elevation": False, "rivers": True, "faults": False})

    def test_4_a_problem_is_told_with_the_report(self) -> None:
        notes = self.here / "notes.txt"
        notes.write_text("x")
        status, answer = self.add(notes)
        self.assertEqual((status, answer["problems"][0]["source"]), (200, "notes.txt"))
        self.assertIn("packs", answer)

    def test_5_removing_takes_the_rivers_away(self) -> None:
        status, report = self.ask("POST", "/api/packs/remove", {"pack": "rivers"})
        self.assertEqual((status, self.available(report)["rivers"]), (200, False))
        self.assertEqual(self.ask("POST", "/api/packs/remove", {"pack": "maps"})[0], 400)

    def test_only_absolute_paths_in_a_list_are_taken(self) -> None:
        for paths_given in ("/tmp/x.zip", [], ["relative.zip"], [1], ["/a"] * (server.MAX_SOURCES + 1)):
            with self.subTest(paths_given):
                status, _ = self.ask("POST", "/api/packs/add", {"job": "x", "paths": paths_given})
                self.assertEqual(status, 400)

    def test_a_page_from_elsewhere_cannot_add_or_remove(self) -> None:
        self.assertEqual(self.ask("POST", "/api/packs/add", {"paths": [str(self.channels)]}, origin="http://evil.example")[0], 403)
        self.assertEqual(self.ask("POST", "/api/packs/remove", {"pack": "rivers"}, origin="http://evil.example")[0], 403)


if __name__ == "__main__":
    unittest.main()


class CalledOffAnswerTest(unittest.TestCase):
    """What the page is told when adding is called off: what went in before, if anything did."""

    def test_nothing_added_before_is_said_to_leave_the_data_as_it_was(self) -> None:
        for partial in (None, packs.Outcome()):
            with self.subTest(partial=partial):
                self.assertEqual(server.called_off(partial), {"error": "已取消，圖資維持原狀", "cancelled": True, "added": []})

    def test_what_was_added_before_is_named(self) -> None:
        added = [{"part": "river-channels", "title": "河道", "edition": "1140101", "verified": True, "source": "riverpoly.zip"}]
        answer = server.called_off(packs.Outcome(added=added))
        self.assertEqual((answer["cancelled"], answer["added"]), (True, added))
        self.assertIn("已加裝河道", answer["error"])
        self.assertNotIn("維持原狀", answer["error"].split("，")[0])


class NotHostedTest(unittest.TestCase):
    """Run in a browser, the server has no shell to hand it files: adding and removing are the application's alone.
    The requests here are harmless whatever the server does (no paths, no such pack): refused, they say so first."""

    def setUp(self) -> None:
        import threading
        self.server = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.server.token = host.new_token()                 # as a server run by hand makes one (server.main)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]

    def post(self, path: str, payload: dict) -> tuple:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(connection.close)
        connection.request("POST", path, body=json.dumps(payload).encode(),
                           headers={"Host": f"127.0.0.1:{self.port}", "Origin": f"http://127.0.0.1:{self.port}",
                                    "Content-Type": "application/json", host.TOKEN_HEADER: self.server.token})
        response = connection.getresponse()
        return response.status, json.loads(response.read() or b"{}")

    def test_adding_and_removing_are_refused(self) -> None:
        for path, payload in (("/api/packs/add", {"job": "x", "paths": []}), ("/api/packs/remove", {"pack": "no-such-pack"})):
            with self.subTest(path):
                status, answer = self.post(path, payload)
                self.assertEqual(status, 403)
                self.assertIn("app", answer["error"])


class CarriedServerTest(unittest.TestCase):
    """The rivers as the application carries them: there from the start; removed, added again, restored."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.here = Path(tempfile.mkdtemp(prefix="chalkmap-server-carried-"))
        cls.carried = cls.here / "carried"
        cls.sources = [pf.shapefile(cls.here / "src" / "riverpoly", "riverpoly", "channels"),
                       pf.shapefile(cls.here / "src" / "riverlin", "riverlin", "tributaries")]
        packs.add(cls.sources, cls.carried, lambda what: None, "build", True)
        cls.process = subprocess.Popen([sys.executable, str(SERVER), "--hosted"], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       env={**os.environ, paths.STATE_VARIABLE: str(cls.here / "state"),
                                            paths.PACKS_VARIABLE: str(cls.here / "packs"), paths.CACHE_VARIABLE: str(cls.here / "cache"),
                                            paths.CARRIED_VARIABLE: str(cls.carried)})
        cls.port, cls.token = host.heard(cls.process.stdout.readline().decode())

    @classmethod
    def tearDownClass(cls) -> None:
        PacksServerTest.tearDownClass.__func__(cls)

    ask = PacksServerTest.ask

    def rivers(self, report: dict) -> dict:
        return next(p for p in report["packs"] if p["id"] == "rivers")

    def test_the_rivers_are_there_from_the_start(self) -> None:
        status, report = self.ask("GET", "/api/packs")
        self.assertEqual(status, 200)
        self.assertEqual((self.rivers(report)["available"], self.rivers(report)["carried"]), (True, True))
        elevation = next(p for p in report["packs"] if p["id"] == "elevation")
        self.assertEqual((elevation["available"], elevation["carried"]), (False, False))

    def test_the_rivers_are_removed_added_again_and_restored(self) -> None:
        # One run, in order: the server's packs folder is shared by this class's tests.
        status, answer = self.ask("POST", "/api/packs/remove", {"pack": "rivers"})
        self.assertEqual(status, 200)
        self.assertEqual((self.rivers(answer)["available"], self.rivers(answer)["setAside"]), (False, True))
        self.assertTrue((self.carried / "river-channels" / "riverpoly.shp").exists())
        status, answer = self.ask("POST", "/api/packs/add", {"job": "carried-add", "paths": [str(s) for s in self.sources], "accept": True})
        self.assertEqual((status, len(answer["added"])), (200, 2), answer.get("problems"))
        self.assertEqual((self.rivers(answer)["available"], self.rivers(answer)["own"]), (True, True))
        status, answer = self.ask("POST", "/api/packs/restore", {"pack": "rivers"})
        self.assertEqual(status, 200)
        self.assertEqual((self.rivers(answer)["carried"], self.rivers(answer)["own"], self.rivers(answer)["setAside"]), (True, False, False))
        status, answer = self.ask("POST", "/api/packs/restore", {"pack": "elevation"})
        self.assertEqual(status, 403)
