"""Being run by an application shell (shell/): which port, telling the shell it, and ending with it.

The shell starts `editor/server.py --hosted`, reads the READY line for the port and the token, and owns
the window. The server ends when the shell's end of its standard input closes, or when told to with SIGTERM.

The token is made anew at every start and goes to the shell over the pipe only: never on a command line or in
the environment, where other programs could read it. Every /api/ request must carry it (editor/server.py), so a
program on the same Mac that is not the shell's page cannot drive the server, whatever Host or Origin it sends.
"""
from __future__ import annotations

import logging
import os
import secrets
import signal
import sys
import threading
from http.server import ThreadingHTTPServer
from typing import Callable

from geomaps import engine

HOST = "127.0.0.1"
HOSTED_PORT = 8775                             # a hosted server's first choice: see hosted_server
READY = "chalkmap-editor ready"                 # followed by the port and the token, on standard output, once a hosted server listens
TOKEN_HEADER = "X-Chalkmap-Token"               # the header every /api/ request carries the token in
TOKEN_PARAMETER = "token"                      # the page's address carries it so (?token=...), for the page to read
log = logging.getLogger("editor")


def new_token() -> str:
    """A secret for one run of the server: 256 random bits, in characters safe in a URL and a header."""
    return secrets.token_urlsafe(32)


def announce(port: int, token: str, stream) -> None:
    """Tells the shell that started this server which port to open, and the token its page must send."""
    stream.write(f"{READY} {port} {token}\n")
    stream.flush()


def heard(line: str) -> tuple:
    """(port, token) from a ready line, as a host reads it (shell/mac/EditorServer.swift does the same)."""
    if not line.startswith(READY + " "):
        raise ValueError(f"not a ready line: {line!r}")
    port, token = line[len(READY) + 1:].strip().split(" ")
    return int(port), token


def stop_when_host_leaves(server, stream) -> None:
    """Stops a hosted server when the shell's end of the pipe closes: it quit, or it crashed."""
    while stream.read(4096):
        pass
    log.info("the application shell is gone: stopping")
    server.shutdown()


def hosted_server(port: int | None, handler) -> ThreadingHTTPServer:
    """A server on `port`, or with none given on HOSTED_PORT if it is free and else on any free port.

    The same port from one launch to the next matters: the web view keeps what the page remembers
    (the chosen resolutions) per address, port included.
    """
    if port:
        return ThreadingHTTPServer((HOST, port), handler)
    try:
        return ThreadingHTTPServer((HOST, HOSTED_PORT), handler)
    except OSError:
        return ThreadingHTTPServer((HOST, 0), handler)


def serve(port: int | None, handler, ready: Callable[[], None], version: str) -> None:
    """Runs for an application shell, which owns the window and decides when this ends. `ready` readies
    what the first request needs; the shell is told the port once it is done."""
    server = hosted_server(port, handler)
    server.hosted = True
    server.token = new_token()
    ready()
    log.info("editor %s hosted at http://%s:%d/", version, HOST, server.server_address[1])
    threading.Thread(target=stop_when_host_leaves, args=[server, sys.stdin.buffer], daemon=True).start()
    told = threading.Event()

    def told_to_stop(signum, frame) -> None:
        # SIGTERM, which the shell sends as it quits: ended like a host that left. shutdown waits for
        # serve_forever, which this handler interrupts, so it is asked for from another thread.
        log.info("told to stop")
        told.set()
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, told_to_stop)
    announce(server.server_address[1], server.token, sys.stdout)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("stopped")
    finally:
        server.server_close()
        # The drawings under way end with this process: their engines must not draw on after it, for nobody.
        engine.stop_all()
    if told.is_set():
        # The thread reading the shell's pipe is still in its read: an ordinary exit would abort waiting for it.
        logging.shutdown()
        os._exit(0)
