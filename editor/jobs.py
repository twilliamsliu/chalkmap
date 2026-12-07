"""The drawings under way, by the name the page gave each, and the one engine they take turns with."""
from __future__ import annotations

import contextlib
import threading
import time

from geomaps import engine
from geomaps.engine import Cancelled

ENGINE = threading.Lock()                      # one drawing at a time: the cache files are shared
ENGINE_POLL_SECONDS = 0.2                      # how often a drawing waiting its turn checks whether it was called off
STAGE_WAITING, STAGE_STARTING = "等前一張圖畫完", "準備中"
MAX_JOB_NAME = 64


class Jobs:
    """The drawings asked for and not yet answered, by the name the page gave each, so the page can ask how
    one is getting on or call it off."""

    def __init__(self) -> None:
        self._watches, self._lock = {}, threading.Lock()

    def open(self, name) -> engine.Watch:
        watch = engine.Watch()
        if isinstance(name, str) and 0 < len(name) <= MAX_JOB_NAME:
            with self._lock:
                self._watches.setdefault(name, watch)      # a name in use stays with the drawing that has it
        return watch

    def close(self, watch: engine.Watch) -> None:
        with self._lock:
            self._watches = {name: w for name, w in self._watches.items() if w is not watch}

    def find(self, name) -> engine.Watch | None:
        with self._lock:
            return self._watches.get(name) if isinstance(name, str) else None



JOBS = Jobs()


# Drawings someone waits on come before those nobody does (the template wall's pictures): a picture waits while one
# of the first waits or is drawn, and one being drawn is called off when such a drawing comes. It is drawn again later.
_turns = threading.Lock()
_waiting = 0                                   # drawings someone waits on, waiting for the engine or holding it
_background: engine.Watch | None = None        # the picture being drawn, to be called off


def take_turn(watch: engine.Watch) -> None:
    """Waits for the engine to be free, and holds it: a picture of the wall being drawn gives way at once. Raises
    Cancelled if the drawing is called off while it waits. The caller lets the engine go with `let_go`."""
    global _waiting
    with _turns:
        _waiting += 1
        if _background is not None:
            _background.cancel()
    watch.stage = STAGE_WAITING
    try:
        while not ENGINE.acquire(timeout=ENGINE_POLL_SECONDS):
            if watch.cancelled:
                raise Cancelled()
    except BaseException:
        with _turns:
            _waiting -= 1
        raise
    watch.stage = STAGE_STARTING


def let_go() -> None:
    """Lets the engine go after `take_turn`."""
    global _waiting
    with _turns:
        _waiting -= 1
    ENGINE.release()


@contextlib.contextmanager
def background_turn(watch: engine.Watch):
    """Holds the engine for a drawing nobody waits on, once no one else waits for it. `watch` is called off when a
    drawing someone waits on comes (the drawing then raises Cancelled)."""
    global _background
    while True:
        with _turns:
            quiet = _waiting == 0
        if quiet and ENGINE.acquire(timeout=ENGINE_POLL_SECONDS):
            with _turns:
                if _waiting == 0:
                    _background = watch
                    break
            ENGINE.release()                   # one came while the engine was being taken: it goes first
        elif not quiet:
            time.sleep(ENGINE_POLL_SECONDS)
    try:
        yield
    finally:
        with _turns:
            _background = None
        ENGINE.release()
