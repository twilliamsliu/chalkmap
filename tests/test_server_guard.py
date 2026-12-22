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

from editor import host, server, terms
from geomaps import catalog, paths

SERVER = Path(server.__file__)


# The server stops at once without these (editor/server.py main), as on a machine with no engine for it.
@unittest.skipUnless(all(p.exists() for p in (catalog.CLI, catalog.COUNTIES_FILE, catalog.FONT_HOME)),
                     "needs the engine, fonts and data of a workspace")
class GuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.state = tempfile.TemporaryDirectory()
        cls.process = subprocess.Popen([sys.executable, str(SERVER), "--hosted"], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       env={**os.environ, paths.STATE_VARIABLE: cls.state.name})
        cls.port, cls.token = host.heard(cls.process.stdout.readline().decode())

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
    def api(self) -> dict:
        """As the page asks its API: its own host, and this run's token."""
        return {**self.own, host.TOKEN_HEADER: self.token}

    @property
    def posting(self) -> dict:
        return {**self.api, "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}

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
        for name in ("evil.example", f"evil.example:{self.port}", f"127.0.0.1.evil.example:{self.port}", None):
            hostless = {key: value for key, value in self.api.items() if key != "Host"}
            status, _, _ = self.ask("GET", "/api/options", {**hostless, "Host": name} if name else hostless)
            self.assertEqual(status, 403, name)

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
        get = lambda: json.loads(self.ask("GET", "/api/terms", self.api)[2])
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


    # The token: no other program on this Mac can drive the server, whatever Host and Origin it sends.

    def test_the_api_answers_no_request_without_this_run_s_token(self) -> None:
        wrong = [None, "", "x", self.token[:-1], self.token + "x", self.token.upper(), "é" * 43]
        for token in wrong:
            headers = {**self.own, **({host.TOKEN_HEADER: token} if token is not None else {})}
            for path in ("/api/options", "/api/packs", "/api/terms", "/api/progress?job=a", "/api/thumbnail/taiwan"):
                self.assertEqual(self.ask("GET", path, headers)[0], 403, (path, token))
            posting = {**headers, "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}
            for path, body in (("/api/packs/add", {"paths": ["/tmp"]}), ("/api/packs/remove", {"pack": "rivers"}),
                               ("/api/cancel", {"job": "a"}), ("/api/terms", {"version": 1}), ("/api/render", {"recipe": {}})):
                self.assertEqual(self.ask("POST", path, posting, json.dumps(body).encode())[0], 403, (path, token))

    def test_with_the_token_it_answers(self) -> None:
        status, _, body = self.ask("GET", "/api/packs", self.api)
        self.assertEqual(status, 200)
        self.assertIn("packs", json.loads(body))
        status, _, body = self.ask("POST", "/api/cancel", self.posting, json.dumps({"job": "none"}).encode())
        self.assertEqual((status, json.loads(body)), (200, {"cancelled": False}))

    def test_a_post_that_says_no_origin_is_refused_even_with_the_token(self) -> None:
        headers = {key: value for key, value in self.posting.items() if key != "Origin"}
        for path, body in (("/api/cancel", {"job": "a"}), ("/api/packs/remove", {"pack": "rivers"}), ("/api/render", {"recipe": {}})):
            self.assertEqual(self.ask("POST", path, headers, json.dumps(body).encode())[0], 403, path)

    def test_the_token_in_an_address_opens_only_the_template_pictures(self) -> None:
        # An <img> cannot send a header: a template's picture may carry the token in its address. Nothing else may.
        query = f"?token={self.token}"
        self.assertNotEqual(self.ask("GET", f"/api/thumbnail/no-such-template{query}", self.own)[0], 403)
        self.assertEqual(self.ask("GET", f"/api/thumbnail/no-such-template?token=wrong", self.own)[0], 403)
        for path in ("/api/options", "/api/packs", "/api/terms"):
            self.assertEqual(self.ask("GET", path + query, self.own)[0], 403, path)
        self.assertEqual(self.ask("POST", "/api/cancel" + query, {**self.own, "Origin": f"http://127.0.0.1:{self.port}",
                                                                 "Content-Type": "application/json"}, b'{"job": "a"}')[0], 403)

    def test_only_which_copy_runs_is_told_without_the_token(self) -> None:
        # A second launch asks this, to know whether to start a server of its own (server.already_running).
        status, _, body = self.ask("GET", "/api/version", self.own)
        self.assertEqual((status, json.loads(body)["app"]), (200, server.APP_NAME))
        status, _, page = self.ask("GET", "/", self.own)
        self.assertEqual(status, 200)
        self.assertNotIn(self.token.encode(), page)                         # the page is served to anyone who asks: never the token


class TokenInLogTest(unittest.TestCase):
    def test_the_token_is_kept_out_of_the_log(self) -> None:
        line = 'GET /?token=SECRET_value-1#taiwan HTTP/1.1 / GET /api/thumbnail/a?again=1&token=SECRET2 HTTP/1.1'
        self.assertNotIn("SECRET", server.TOKEN_IN_LOG.sub(r"\1…", line))


if __name__ == "__main__":
    unittest.main()
