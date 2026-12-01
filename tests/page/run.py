#!/usr/bin/env python3
"""Runs the page tests: each file in this folder, in the real editor page, in the real web view.

    python3 tests/page/run.py [NAME ...]        (names of test files, without ".test.js"; default all)

A test file is the body of an async function, after helpers.js. The Mac shell runs it (`--page-test`)
against this checkout's server and prints what it returns. Needs what drawing needs: the workspace
around this repo (engine, fonts, data) and the Swift compiler. A window comes up for each file.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
from editor import terms                                       # noqa: E402
from geomaps import paths                                      # noqa: E402
from tests import pack_files                                   # noqa: E402
SHELL_SOURCES = sorted((REPO / "shell" / "mac").glob("*.swift"))
MARK = "page-test: "
FIRST_LAUNCH = "// page-test: first launch"        # a test file that begins so starts with the terms not agreed to
NO_PACKS = "// page-test: no data packs"           # a test file with this line starts with no data sets added, and a cache of its own
CARRIED = "// page-test: rivers carried"          # ... and the rivers carried, as the application comes with them
WORKSPACE = REPO.parent
FILE_PATIENCE_SECONDS = 480


def shell(folder: Path) -> Path:
    """The development shell, compiled from this checkout."""
    program = folder / "Chalkmap-test"
    subprocess.run(["swiftc", "-swift-version", "5", "-O", "-target", "arm64-apple-macos13.0",
                    *(str(source) for source in SHELL_SOURCES), "-o", str(program)], check=True)
    return program


def run_file(program: Path, file: Path, folder: Path) -> list:
    """The results of one test file: [{"name", "ok", "why"?}]. A file that could not be run is one failed result."""
    script = folder / f"{file.stem}.js"
    # Where the agencies' downloads are, for a test that adds data as a user would. The active faults' layer file is
    # not passed on (DATA-SOURCES.md): a stand-in made as the Python tests make it does, for the test that it is refused.
    faults = pack_files.fault_layer(folder / "fault" / "fault_4326_v2.json")
    places = json.dumps({"raw": str(WORKSPACE / "data" / "raw"), "repo": str(REPO), "faults": str(faults)})
    script.write_text(f"const PAGE_TEST_DATA = {places};\n" + (HERE / "helpers.js").read_text(encoding="utf-8") + "\n"
                      + file.read_text(encoding="utf-8") + "\nreturn await runTests();\n", encoding="utf-8")
    text = file.read_text(encoding="utf-8")
    env = {**os.environ, paths.STATE_VARIABLE: str(folder / f"{file.stem}-state")}
    if NO_PACKS in text:
        env |= {paths.PACKS_VARIABLE: str(folder / f"{file.stem}-packs"), paths.CACHE_VARIABLE: str(folder / f"{file.stem}-cache")}
    if CARRIED in text:          # the workspace's added rivers, laid out as the application's own are, read in their place
        env |= {paths.CARRIED_VARIABLE: str(WORKSPACE / "data" / "packs")}
    # Each file has its own folder for what the user has said once and for all, as on a computer of its own.
    state = folder / f"{file.stem}-state"
    if not file.read_text(encoding="utf-8").startswith(FIRST_LAUNCH):
        version, text = terms.read()
        terms.accept(state, version, text, "page-test")
    try:
        done = subprocess.run([str(program), "--server", str(REPO / "editor" / "server.py"), "--page-test", str(script)],
                              capture_output=True, text=True, timeout=FILE_PATIENCE_SECONDS, env=env)
    except subprocess.TimeoutExpired:
        return [{"name": "(the whole file)", "ok": False, "why": f"not finished after {FILE_PATIENCE_SECONDS} seconds"}]
    said = next((line[len(MARK):] for line in done.stdout.splitlines() if line.startswith(MARK)), None)
    try:
        results = json.loads(said) if said else None
    except json.JSONDecodeError:
        results = None
    if not isinstance(results, list):
        return [{"name": "(the whole file)", "ok": False, "why": said or (done.stdout + done.stderr)[-800:] or "the shell said nothing"}]
    return results


SHELL_MARK = "shell-test: "
SHELL_TESTS = "shell"                  # the name that picks the shell's own scenarios (shell/mac/ShellTest.swift)
SCENARIO_PATIENCE_SECONDS = 300


def run_scenario(program: Path, name: str, folder: Path) -> dict:
    """One of the shell's own scenarios, in a program of its own, with the terms agreed to in a folder of its own."""
    state = folder / f"shell-{abs(hash(name))}-state"
    version, text = terms.read()
    terms.accept(state, version, text, "shell-test")
    env = {**os.environ, paths.STATE_VARIABLE: str(state)}
    try:
        done = subprocess.run([str(program), "--server", str(REPO / "editor" / "server.py"), "--shell-test", name],
                              capture_output=True, text=True, timeout=SCENARIO_PATIENCE_SECONDS, env=env)
    except subprocess.TimeoutExpired:
        return {"name": name, "ok": False, "why": f"not finished after {SCENARIO_PATIENCE_SECONDS} seconds"}
    said = next((line[len(SHELL_MARK):] for line in done.stdout.splitlines() if line.startswith(SHELL_MARK)), None)
    if said == "ok":
        return {"name": name, "ok": True}
    return {"name": name, "ok": False, "why": said or (done.stdout + done.stderr)[-800:] or "the shell said nothing"}


def scenarios(program: Path) -> list:
    listed = subprocess.run([str(program), "--server", str(REPO / "editor" / "server.py"), "--shell-test", "list"],
                            capture_output=True, text=True, timeout=60, check=True)
    return [line for line in listed.stdout.splitlines() if line.strip()]


def main() -> int:
    wanted = sys.argv[1:]
    files = sorted(file for file in HERE.glob("*.test.js") if not wanted or file.name.removesuffix(".test.js") in wanted)
    with_shell = not wanted or SHELL_TESTS in wanted
    if not files and not with_shell:
        print("no such test file")
        return 2
    failed = total = 0
    with tempfile.TemporaryDirectory(prefix="chalkmap-page-test-") as temporary:
        folder = Path(temporary)
        program = shell(folder)
        for file in files:
            print(file.name)
            for result in run_file(program, file, folder):
                total += 1
                failed += not result["ok"]
                print(f"  {'ok  ' if result['ok'] else 'FAIL'} {result['name']}")
                if not result["ok"]:
                    print("       " + str(result.get("why", "")).replace("\n", "\n       "))
        if with_shell:
            print("the shell's own scenarios")
            for name in scenarios(program):
                result = run_scenario(program, name, folder)
                total += 1
                failed += not result["ok"]
                print(f"  {'ok  ' if result['ok'] else 'FAIL'} {name}")
                if not result["ok"]:
                    print("       " + str(result.get("why", "")).replace("\n", "\n       "))
    print(f"\n{total - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
