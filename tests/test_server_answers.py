"""What the server answers when a drawing fails, is called off, or waits; and when an adding is under way.

The server runs in this process, hosted, with the drawing itself stood in for: these are its answers, not the engine's.
"""
from __future__ import annotations

import http.client
import json
import logging
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from editor import host, jobs, server
from geomaps import catalog, contours, engine, recipe, render

PATIENCE = 10


@unittest.skipUnless(catalog.COUNTIES_FILE.exists(), "needs the workspace's counties")
class AnswersTest(unittest.TestCase):
    def setUp(self) -> None:
        log = logging.getLogger("editor")                  # the failures are meant: their log lines would only be noise here
        self.addCleanup(log.setLevel, log.level)
        log.setLevel(logging.CRITICAL)
        self.server = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.server.hosted = True
        self.server.token = host.new_token()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]

    def ask(self, method: str, path: str, payload=None, raw: bytes | None = None) -> tuple:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=PATIENCE)
        self.addCleanup(connection.close)
        body = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
        connection.request(method, path, body=body, headers={"Host": f"127.0.0.1:{self.port}", "Origin": f"http://127.0.0.1:{self.port}",
                                                                       "Content-Type": "application/json", host.TOKEN_HEADER: self.server.token})
        response = connection.getresponse()
        data = response.read()
        try:
            return response.status, json.loads(data or b"{}")
        except ValueError:
            return response.status, data

    def drawing(self, fake):
        patcher = mock.patch.object(server.render, "render", fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def in_background(self, *args) -> dict:
        """Asks in another thread; the answer lands in the dict given back, under "answer"."""
        got = {}
        thread = threading.Thread(target=lambda: got.setdefault("answer", self.ask(*args)))
        thread.start()
        self.addCleanup(thread.join, PATIENCE)
        got["thread"] = thread
        return got

    def stage_of(self, job: str, wanted: str) -> str:
        end = time.monotonic() + PATIENCE
        while time.monotonic() < end:
            _, answer = self.ask("GET", f"/api/progress?job={job}")
            if answer["stage"] == wanted:
                return wanted
            time.sleep(0.02)
        return answer["stage"]

    def test_each_failure_has_its_own_answer_and_says_no_more_than_it_should(self) -> None:
        cases = [(recipe.RecipeError("紙張太小"), 422, "紙張太小"), (engine.EngineError("引擎回報錯誤"), 502, "引擎回報錯誤"),
                 (contours.ElevationError("高程資料讀不出來"), 502, "高程資料讀不出來"),
                 (RuntimeError("/Users/someone/secret path"), 500, "未預期")]
        for raised, status, words in cases:
            with self.subTest(type(raised).__name__):
                self.drawing(mock.Mock(side_effect=raised))
                got, answer = self.ask("POST", "/api/render", {"recipe": {}, "job": "j"})
                self.assertEqual(got, status)
                self.assertIn(words, answer["error"])
                self.assertNotIn("secret", answer["error"])

    def test_a_request_that_is_not_one_is_a_bad_request(self) -> None:
        self.drawing(mock.Mock(side_effect=AssertionError("must not draw")))
        for path, raw in (("/api/render", b"not json"), ("/api/render", b"[1, 2]"), ("/api/export", json.dumps({"recipe": {}, "format": "gif"}).encode())):
            with self.subTest(path=path, raw=raw):
                got, answer = self.ask("POST", path, raw=raw)
                self.assertEqual(got, 400)
                self.assertIn("請求格式不對", answer["error"])
        got, answer = self.ask("POST", "/api/render", {"recipe": {}, "dpi": 7})
        self.assertEqual((got, "解析度" in answer["error"]), (422, True))

    def test_a_drawing_says_how_it_goes_and_can_be_called_off(self) -> None:
        started = threading.Event()

        def slow(given, out, dpi, cat=None, canvas=None):
            engine.stage("繪圖中")
            started.set()
            while True:
                time.sleep(0.02)
                engine.stage("繪圖中")              # raises Cancelled once called off

        self.drawing(slow)
        asked = self.in_background("POST", "/api/render", {"recipe": {}, "job": "slow-one"})
        self.assertTrue(started.wait(PATIENCE))
        self.assertEqual(self.stage_of("slow-one", "繪圖中"), "繪圖中")
        self.assertEqual(self.ask("POST", "/api/cancel", {"job": "slow-one"}), (200, {"cancelled": True}))
        asked["thread"].join(PATIENCE)
        status, answer = asked["answer"]
        self.assertEqual((status, answer["cancelled"]), (409, True))
        self.assertEqual(self.ask("POST", "/api/cancel", {"job": "slow-one"}), (200, {"cancelled": False}))      # answered already
        self.assertEqual(self.ask("GET", "/api/progress?job=slow-one"), (200, {"stage": ""}))

    def test_a_drawing_waits_its_turn_and_can_be_called_off_while_it_waits(self) -> None:
        self.drawing(mock.Mock(side_effect=AssertionError("must not draw")))
        self.assertTrue(jobs.ENGINE.acquire(timeout=PATIENCE))
        try:
            asked = self.in_background("POST", "/api/render", {"recipe": {}, "job": "waiting"})
            self.assertEqual(self.stage_of("waiting", jobs.STAGE_WAITING), jobs.STAGE_WAITING)
            self.assertEqual(self.ask("POST", "/api/cancel", {"job": "waiting"}), (200, {"cancelled": True}))
            asked["thread"].join(PATIENCE)
            self.assertEqual(asked["answer"][0], 409)
        finally:
            jobs.ENGINE.release()

    def test_adding_while_another_adding_is_under_way_is_refused(self) -> None:
        source = Path(tempfile.mkdtemp()) / "riverpoly.zip"
        self.assertTrue(server.ADDING.acquire(timeout=PATIENCE))
        try:
            status, answer = self.ask("POST", "/api/packs/add", {"job": "add", "paths": [str(source)]})
        finally:
            server.ADDING.release()
        self.assertEqual(status, 409)
        self.assertIn("正在加裝", answer["error"])


if __name__ == "__main__":
    unittest.main()
