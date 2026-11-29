"""The editor server when an application shell runs it: how it reports its port and when it stops."""
from __future__ import annotations

import io
import json
import socket
import subprocess
import sys
import unittest
import urllib.request
from pathlib import Path

from editor import host, server
from geomaps import catalog

SERVER = Path(server.__file__)
STARTUP_SECONDS = 20


class FakeServer:
    def __init__(self) -> None:
        self.stopped = False

    def shutdown(self) -> None:
        self.stopped = True


class AnnounceTest(unittest.TestCase):
    def test_writes_one_line_with_the_port_and_the_token(self) -> None:
        stream = io.StringIO()
        host.announce(49152, "abc_DEF-123", stream)
        self.assertEqual(stream.getvalue(), "chalkmap-editor ready 49152 abc_DEF-123\n")

    def test_the_line_parses_back(self) -> None:
        stream = io.StringIO()
        token = host.new_token()
        host.announce(8765, token, stream)
        self.assertEqual(host.heard(stream.getvalue()), (8765, token))
        with self.assertRaises(ValueError):
            host.heard("something else 8765 x")

    def test_each_token_is_new_long_and_fit_for_a_header_and_an_address(self) -> None:
        tokens = {host.new_token() for _ in range(50)}
        self.assertEqual(len(tokens), 50)
        for token in tokens:
            self.assertGreaterEqual(len(token), 43)                        # 256 bits
            self.assertRegex(token, r"^[A-Za-z0-9_-]+$")


class HostLeavesTest(unittest.TestCase):
    def test_stops_when_the_stream_ends(self) -> None:
        fake = FakeServer()
        host.stop_when_host_leaves(fake, io.BytesIO(b""))
        self.assertTrue(fake.stopped)

    def test_reads_past_anything_the_host_writes(self) -> None:
        fake = FakeServer()
        host.stop_when_host_leaves(fake, io.BytesIO(b"x" * 10000))
        self.assertTrue(fake.stopped)


class HostedPortTest(unittest.TestCase):
    def _serve(self, port: int | None):
        made = host.hosted_server(port, server.Handler)
        self.addCleanup(made.server_close)
        return made

    def _taken(self) -> int:
        """A port something else is listening on."""
        other = socket.socket()
        self.addCleanup(other.close)
        other.bind((host.HOST, 0))
        other.listen()
        return other.getsockname()[1]

    def test_moves_to_a_free_port_when_its_usual_one_is_taken(self) -> None:
        usual = self._taken()
        original, host.HOSTED_PORT = host.HOSTED_PORT, usual
        self.addCleanup(setattr, host, "HOSTED_PORT", original)
        self.assertNotIn(self._serve(None).server_address[1], (usual, 0))

    def test_a_port_asked_for_is_not_replaced(self) -> None:
        with self.assertRaises(OSError):
            self._serve(self._taken())


@unittest.skipUnless(all(p.exists() for p in (catalog.CLI, catalog.COUNTIES_FILE, catalog.FONT_HOME)),
                     "needs the engine, fonts and data of a workspace")
class HostedProcessTest(unittest.TestCase):
    def setUp(self) -> None:
        self.process = subprocess.Popen([sys.executable, str(SERVER), "--hosted"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(self._end)
        line = self.process.stdout.readline().decode().strip()
        self.assertTrue(line.startswith(host.READY), line)
        self.port, self.token = host.heard(line)

    def _end(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
        for stream in (self.process.stdin, self.process.stdout):
            stream.close()

    def _get(self, path: str) -> dict:
        asked = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers={host.TOKEN_HEADER: self.token})
        with urllib.request.urlopen(asked, timeout=10) as response:
            return json.loads(response.read())

    def test_answers_on_the_port_it_announced(self) -> None:
        self.assertNotEqual(self.port, server.DEFAULT_PORT)        # a browser copy may be running there
        self.assertEqual(self._get("/api/version")["app"], server.APP_NAME)

    def test_tells_the_page_it_is_hosted(self) -> None:
        self.assertIs(self._get("/api/options")["hosted"], True)

    def test_stops_when_the_host_closes_its_end(self) -> None:
        self.process.stdin.close()
        self.assertEqual(self.process.wait(timeout=STARTUP_SECONDS), 0)

    def test_told_to_stop_it_ends_as_when_the_host_leaves(self) -> None:
        # The shell sends SIGTERM as it quits: the server ends through its own clean-up, which stops any engine still running.
        self.process.terminate()
        self.assertEqual(self.process.wait(timeout=STARTUP_SECONDS), 0)


if __name__ == "__main__":
    unittest.main()
