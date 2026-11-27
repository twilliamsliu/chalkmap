"""The drawings under way, by the name the page gave each, and the one engine they take turns with."""
from __future__ import annotations

import threading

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


def take_turn(watch: engine.Watch) -> None:
    """Waits for the engine to be free, and holds it. Raises Cancelled if the drawing is called off while it waits."""
    watch.stage = STAGE_WAITING
    while not ENGINE.acquire(timeout=ENGINE_POLL_SECONDS):
        if watch.cancelled:
            raise Cancelled()
    watch.stage = STAGE_STARTING
