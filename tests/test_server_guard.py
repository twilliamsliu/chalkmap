"""Who the editor's server answers, and what it will not hand over: asked as a hostile page or process would."""
from __future__ import annotations

import http.client
import json
import os
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

from editor import server, terms
from geomaps import paths

SERVER = Path(server.__file__)


class GuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.state = tempfile.TemporaryDirectory()
        cls.process = subprocess.Popen([sys.executable, str(SERVER), "--hosted"], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       env={**os.environ, paths.STATE_VARIABLE: cls.state.name})
        cls.port = int(cls.process.stdout.readline().decode().strip().rsplit(" ", 1)[1])

    @classmethod
    def tearDownClass(cls) -> None:
        cls.process.kill()
        cls.process.wait()
        for stream in (cls.process.stdin, cls.process.stdout):
            stream.close()
        cls.state.cleanup()

    def ask(self, method: str, path: str, headers: dict | None = None, body: bytes | None = None) -> tuple:
        """(status, headers, body) of a request sent with exactly these headers: no Host unless one is given."""
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(connection.close)
        connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for name, value in (headers or {}).items():
            connection.putheader(name, value)
        if body is not None and "Content-Length" not in (headers or {}):
            connection.putheader("Content-Length", str(len(body)))
        connection.endheaders()
        if body:
            connection.send(body)
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()

    @property
    def own(self) -> dict:
        return {"Host": f"127.0.0.1:{self.port}"}

    @property
    def posting(self) -> dict:
        return {**self.own, "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}

    def test_its_own_page_is_served_with_a_policy_that_keeps_other_content_out(self) -> None:
        status, headers, _ = self.ask("GET", "/", self.own)
        self.assertEqual(status, 200)
        policy = headers["Content-Security-Policy"]
        for part in ("default-src 'self'", "frame-ancestors 'none'", "base-uri 'none'", "form-action 'none'"):
            self.assertIn(part, policy)
        self.assertNotIn("unsafe", policy)
        self.assertNotIn("Access-Control-Allow-Origin", headers)       # no other site may read an answer

    def test_a_name_that_is_not_this_machine_is_refused(self) -> None:
        # A page elsewhere whose name has been pointed at 127.0.0.1 still sends its own name as the host.
        for host in ("evil.example", f"evil.example:{self.port}", f"127.0.0.1.evil.example:{self.port}", None):
            status, _, _ = self.ask("GET", "/api/options", {"Host": host} if host else {})
            self.assertEqual(status, 403, host)

    def test_a_page_from_elsewhere_cannot_ask_for_a_drawing(self) -> None:
        body = json.dumps({"recipe": {}, "dpi": 80}).encode()
        for origin in ("http://evil.example", "null", f"http://evil.example:{self.port}", f"https://127.0.0.1:{self.port}"):
            for kind in ("application/json", "text/plain"):
                status, _, _ = self.ask("POST", "/api/render", {**self.own, "Origin": origin, "Content-Type": kind}, body)
                self.assertEqual(status, 403, (origin, kind))

    def test_only_the_page_s_own_files_are_served(self) -> None:
        for path in ("/../server.py", "/static/../../server.py", "/%2e%2e/server.py", "/..%2f..%2fserver.py", "//etc/passwd",
                     "/%2e%2e/%2e%2e/%2e%2e/etc/passwd", "/static/app.js%00.png", "/.git/config", "/help.md"):
            status, _, body = self.ask("GET", path, self.own)
            self.assertEqual((status, body), (404, b'{"error": "not found"}'), path)

    def test_a_body_that_is_no_recipe_is_refused_without_a_fault(self) -> None:
        deep = b"[" * 20000 + b"]" * 20000
        cases = [({"Content-Length": "999999999999"}, b"{}"), ({"Content-Length": "-5"}, b"{}"), ({}, b"not json"), ({}, b"[]"), ({}, deep)]
        for extra, body in cases:
            status, _, _ = self.ask("POST", "/api/render", {**self.posting, **extra}, body)
            self.assertEqual(status, 400, (extra, body[:20]))
        self.assertEqual(self.ask("GET", "/api/version", self.own)[0], 200)        # and it is still there to answer

    def test_the_terms_are_agreed_to_only_as_they_are_now_and_only_by_its_own_page(self) -> None:
        version, _ = terms.read()
        get = lambda: json.loads(self.ask("GET", "/api/terms", self.own)[2])
        self.assertFalse(get()["accepted"])
        body = lambda v: json.dumps({"version": v}).encode()
        self.assertEqual(self.ask("POST", "/api/terms", {**self.posting, "Origin": "http://evil.example"}, body(version))[0], 403)
        for stale in (version + 1, version - 1, str(version), True, None):
            self.assertEqual(self.ask("POST", "/api/terms", self.posting, body(stale))[0], 409, stale)
        self.assertFalse(get()["accepted"])
        status, _, answer = self.ask("POST", "/api/terms", self.posting, body(version))
        self.assertEqual((status, json.loads(answer)["accepted"]), (200, True))
        self.assertTrue(get()["accepted"])
        self.assertTrue((Path(self.state.name) / terms.RECORD).exists())


if __name__ == "__main__":
    unittest.main()
