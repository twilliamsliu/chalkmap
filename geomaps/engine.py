"""Runs rustgis-cli. The only module that starts the engine."""
from __future__ import annotations

import contextvars
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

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


def checkpoint() -> None:
    """Raises Cancelled if the drawing was called off: for long work of the program's own, between its steps."""
    watch = WATCH.get()
    if watch is not None and watch.cancelled:
        raise Cancelled()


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


# The longest command line an engine run is given. Windows takes no more than 32,767 characters, and a map with many
# commands (eight climate charts, many notes) passes that: such a run is split into parts that hand the map on through
# a project file (`--save`, then `--project`), which draws the same picture to the byte. The same everywhere, so that
# what Windows needs is also what the Mac does and its tests try.
MAX_COMMAND_LINE = 30_000
PROJECT_SUFFIX = ".rgis"                      # what the engine opens as a project


def line_length(arguments: list) -> int:
    """How long these arguments make a command line as Windows writes it: each quoted where it has spaces or quotes,
    every quote inside escaped (subprocess.list2cmdline), and a space before each. The longest of the systems."""
    return len(subprocess.list2cmdline(arguments)) + 1 if arguments else 0


def parts(data_args: list, commands: list, limit: int) -> list:
    """The commands (pairs: "--cmd", "id={json}") in runs whose command lines stay within `limit` with room for
    the engine, the data or the project before them and the project saved after: [[commands], ...], in order."""
    room = limit - line_length(data_args) - 600    # the engine's path, "run", --project/--save and their paths
    runs, current, size = [], [], 0
    for at in range(0, len(commands), 2):
        pair = commands[at:at + 2]
        length = line_length(pair)
        if current and size + length > room:
            runs.append(current)
            current, size = [], 0
        current, size = [*current, *pair], size + length
    return [*runs, current] if current else runs or [[]]


def run(data: list, commands: list, limit: int = MAX_COMMAND_LINE) -> list:
    """Loads the data files, runs the commands, and returns the engine's notes (stderr lines worth keeping).

    The engine finds the Traditional Chinese fonts in the program's font folder (`environment`), and writes
    nothing to the user's own folders. Raises Cancelled when the drawing's Watch is cancelled. Commands too many
    for one command line go in several runs (`parts`), the map handed on through a project file in a folder of
    their own, removed after.
    """
    data_args = [a for path in data for a in ("--data", str(path))]
    runs = parts(data_args, commands, limit)
    if len(runs) == 1:
        return _run_once([*data_args, *commands])
    notes = []
    with tempfile.TemporaryDirectory(prefix="chalkmap-parts-") as folder:
        given = data_args
        for number, part in enumerate(runs):
            checkpoint()                       # a part ending at once never gives its watch a look: called off, no more
            last = number == len(runs) - 1
            saved = Path(folder) / f"part-{number}{PROJECT_SUFFIX}"
            notes += _run_once([*given, *part, *([] if last else ["--save", str(saved)])])
            given = ["--project", str(saved)]
    return notes


def _run_once(arguments: list) -> list:
    """One run of the engine with these arguments after "run": its notes, or EngineError."""
    args = [str(catalog.CLI), "run", *arguments]
    try:
        process = subprocess.Popen(args, **popen_options())
    except FileNotFoundError as error:
        raise EngineError(f"找不到出圖引擎：{catalog.CLI}") from error
    except OSError as error:                  # kept from running (an antivirus, a permission), or its command line too long
        raise EngineError(f"出圖引擎沒辦法執行：{error.strerror or error}") from error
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
