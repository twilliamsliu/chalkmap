"""Runs rustgis-cli. The only module that starts the engine."""
from __future__ import annotations

import json
import os
import subprocess

from . import catalog

TIMEOUT_SECONDS = 120
NOISE = ("the .prj file: the datum", "positions of", "Opened ", "Exported ", "Saved ")   # stderr lines that are routine


class EngineError(RuntimeError):
    """The engine failed, or drew something other than what was asked (it warns but still exits 0)."""


def cmd(name: str, params: dict | None = None) -> list:
    """One engine command as command-line arguments."""
    return ["--cmd", name if params is None else f"{name}={json.dumps(params, ensure_ascii=False)}"]


def gp(tool: str, **params) -> list:
    return cmd("gp.run", {"tool": tool, "params": params})


def run(data: list, commands: list) -> list:
    """Loads the data files, runs the commands, and returns the engine's notes (stderr lines worth keeping).

    HOME points at the project's font folder so the engine finds the Traditional Chinese fonts there
    and writes nothing to the real home directory.
    """
    args = [str(catalog.CLI), "run", *(a for path in data for a in ("--data", str(path))), *commands]
    try:
        result = subprocess.run(args, env={**os.environ, "HOME": str(catalog.FONT_HOME)},
                                capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
    except FileNotFoundError as error:
        raise EngineError(f"找不到出圖引擎：{catalog.CLI}") from error
    except subprocess.TimeoutExpired as error:
        raise EngineError(f"出圖超過 {TIMEOUT_SECONDS} 秒，已中止") from error
    notes = [line.removeprefix("rustgis-cli: ") for line in result.stderr.splitlines()
             if line.strip() and not any(n in line for n in NOISE)]
    warnings = [line.strip() for line in result.stdout.splitlines() if '"warning"' in line]
    if result.returncode != 0:
        raise EngineError("引擎回報錯誤：" + (notes[-1] if notes else f"exit {result.returncode}"))
    if warnings:
        raise EngineError("引擎沒有照設定畫（多半是字型載不進來）：" + warnings[0][:200])
    return notes
