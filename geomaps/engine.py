"""Runs rustgis-cli. The only module that starts the engine."""
from __future__ import annotations

import contextvars
import json
import os
import subprocess
import sys
import threading
import time

from . import catalog

TIMEOUT_SECONDS = 120
POLL_SECONDS = 0.2                            # how often a running engine is checked for being called off
NOISE = ("the .prj file: the datum", "positions of", "Opened ", "Exported ", "Saved ")   # stderr lines that are routine


_RUNNING: set = set()                         # the engines started and not yet ended, for stop_all
_RUNNING_LOCK = threading.Lock()


def running() -> int:
    """How many engines are running now."""
    with _RUNNING_LOCK:
        return len(_RUNNING)


def stop_all() -> None:
    """Kills every engine still running: the program is ending, and nothing will wait for what they draw.
    Each drawing that started one then fails as an engine that was stopped."""
    with _RUNNING_LOCK:
        processes = list(_RUNNING)
    for process in processes:
        try:
            process.kill()
        except OSError:                        # it ended meanwhile
            pass


class EngineError(RuntimeError):
    """The engine failed, or drew something other than what was asked (it warns but still exits 0)."""


def cmd(name: str, params: dict | None = None) -> list:
    """One engine command as command-line arguments."""
    return ["--cmd", name if params is None else f"{name}={json.dumps(params, ensure_ascii=False)}"]


def gp(tool: str, **params) -> list:
    return cmd("gp.run", {"tool": tool, "params": params})


class Cancelled(Exception):
    """The user called the drawing off."""


class Watch:
    """One drawing as seen from outside it: which step it is at, and a way to call it off.

    Whoever asks for the drawing makes one and puts it in WATCH; another thread may read `stage` or call `cancel`.
    """

    def __init__(self) -> None:
        self.stage = ""
        self._stop = threading.Event()

    def cancel(self) -> None:
        self._stop.set()

    @property
    def cancelled(self) -> bool:
        return self._stop.is_set()


WATCH: contextvars.ContextVar = contextvars.ContextVar("watch", default=None)


def stage(name: str) -> None:
    """Says which step the drawing has reached. Raises Cancelled if it was called off meanwhile."""
    watch = WATCH.get()
    if watch is None:
        return
    if watch.cancelled:
        raise Cancelled()
    watch.stage = name


def _finish(process: subprocess.Popen) -> tuple:
    """The engine's (stdout, stderr) once it ends; stopped when the drawing is called off or takes too long."""
    watch, deadline = WATCH.get(), time.monotonic() + TIMEOUT_SECONDS
    while True:
        try:
            return process.communicate(timeout=POLL_SECONDS)
        except subprocess.TimeoutExpired:
            cancelled = watch is not None and watch.cancelled
            if not cancelled and time.monotonic() < deadline:
                continue
            process.kill()
            process.communicate()
            if cancelled:
                raise Cancelled() from None
            raise EngineError(f"出圖超過 {TIMEOUT_SECONDS} 秒，已中止") from None
        except BaseException:                  # its output could not be read, or this thread is being stopped
            process.kill()
            process.wait()
            raise


def environment(platform: str = sys.platform, base: dict | None = None) -> dict:
    """The engine's environment. It scans the user's own font folder: $HOME/Library/Fonts on macOS, and
    %LOCALAPPDATA%\\Microsoft\\Windows\\Fonts on Windows (besides the system's), so that is pointed at the
    program's font folder, laid out so on each (geomaps.paths FONT_FOLDERS). On Windows LOCALAPPDATA is also
    where it would keep its own files: they are sent to the program's cache instead."""
    env = {**(os.environ if base is None else base), "HOME": str(catalog.FONT_HOME)}
    if platform.startswith("win"):
        env["LOCALAPPDATA"] = str(catalog.FONT_HOME)
        env["RUSTGIS_APP_DATA_DIR"] = env["RUSTGIS_CACHE_DIR"] = str(catalog.CACHE / "engine")
    return env


def popen_options(platform: str = sys.platform) -> dict:
    """How the engine is started. Its standard input is empty: otherwise it is the server's, which under an
    application shell is a pipe that stays open while the program runs, and an engine that reads it waits for ever.
    On Windows it opens no console window of its own."""
    options = {"env": environment(platform), "stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE,
               "stderr": subprocess.PIPE, "text": True, "encoding": "utf-8", "errors": "replace"}
    if platform.startswith("win"):
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return options


def run(data: list, commands: list) -> list:
    """Loads the data files, runs the commands, and returns the engine's notes (stderr lines worth keeping).

    The engine finds the Traditional Chinese fonts in the program's font folder (`environment`), and writes
    nothing to the user's own folders. Raises Cancelled when the drawing's Watch is cancelled.
    """
    args = [str(catalog.CLI), "run", *(a for path in data for a in ("--data", str(path))), *commands]
    try:
        process = subprocess.Popen(args, **popen_options())
    except FileNotFoundError as error:
        raise EngineError(f"找不到出圖引擎：{catalog.CLI}") from error
    with _RUNNING_LOCK:
        _RUNNING.add(process)
    try:
        stdout, stderr = _finish(process)
    finally:
        with _RUNNING_LOCK:
            _RUNNING.discard(process)
    notes = [line.removeprefix("rustgis-cli: ") for line in stderr.splitlines()
             if line.strip() and not any(n in line for n in NOISE)]
    warnings = [line.strip() for line in stdout.splitlines() if '"warning"' in line]
    if process.returncode != 0:
        raise EngineError("引擎回報錯誤：" + (notes[-1] if notes else f"exit {process.returncode}"))
    if warnings:
        raise EngineError("引擎沒有照設定畫（多半是字型載不進來）：" + warnings[0][:200])
    return notes
