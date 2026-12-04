#!/usr/bin/env python3
"""Downloads what the builds take from elsewhere, as packaging/pins.json names it, checks it, and puts it where the
builds and tests look (the workspace around this repository, docs/DEVELOPMENT.md).

    python3 packaging/fetch.py engine python windows inputs        any of them; all by default

    engine    RustGIS rustgis-cli for macOS             -> tools/<its folder>/
    python    CPython for macOS (python-build-standalone) -> tools/python-build-standalone/unpacked/python/
    windows   CPython and RustGIS for Windows (x64)     -> tools/windows/ (as downloaded: build_windows.py unpacks them)
    inputs    the data and fonts the builds read        -> data/, fonts/ (packaging/build_inputs.py), and fonts/home/

Every download is checked against its SHA-256 in pins.json before anything is unpacked; one that differs stops here.
Something already in place and right is not downloaded again. Uses nothing but Python's standard library.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKSPACE = REPO.parent
TOOLS = WORKSPACE / "tools"
PINS = json.loads((REPO / "packaging/pins.json").read_text(encoding="utf-8"))
CHUNK = 1 << 20
TIMEOUT_SECONDS = 120


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, target: Path, sha256: str) -> Path:
    """`url` to `target`, unless it is there already with the checksum; stops unless what comes is the file pinned."""
    if target.is_file() and sha256_of(target) == sha256:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_name(target.name + ".part")
    sys.stdout.write(f"downloading {url}\n")
    request = urllib.request.Request(url, headers={"User-Agent": "chalkmap-build"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as answer, open(draft, "wb") as out:
        shutil.copyfileobj(answer, out, CHUNK)
    found = sha256_of(draft)
    if found != sha256:
        draft.unlink()
        sys.exit(f"{url} is not the file pinned:\n  pinned {sha256}\n  found  {found}")
    draft.replace(target)
    return target


def unpack_tar(archive: Path, into: Path) -> None:
    """Unpacks a tar archive, refusing a member that would land outside `into` (an absolute path, "..", a link out).
    Python 3.12 and later do this themselves (filter="data"); older ones are checked here first."""
    with tarfile.open(archive) as tar:
        try:
            tar.extractall(into, filter="data")
            return
        except TypeError:                                   # no filter before Python 3.12
            pass
        root = Path(into).resolve()
        for member in tar.getmembers():
            target = (root / member.name).resolve()
            linked = (target.parent / member.linkname).resolve() if member.issym() or member.islnk() else target
            if root not in (target, *target.parents) or root not in (linked, *linked.parents) or member.isdev():
                raise SystemExit(f"{archive.name}: {member.name} would land outside {into}")
        tar.extractall(into)


def fetch_engine() -> None:
    pins = PINS["engine"]
    binary = TOOLS / pins["folder"] / pins["binary"]["path"]
    if binary.is_file() and sha256_of(binary) == pins["binary"]["sha256"]:
        return
    archive = download(pins["tarball"]["url"], TOOLS / "dist" / pins["tarball"]["file"], pins["tarball"]["sha256"])
    unpack_tar(archive, TOOLS)
    if sha256_of(binary) != pins["binary"]["sha256"]:
        sys.exit(f"{binary} is not the engine pinned")


def fetch_python() -> None:
    pins = PINS["python"]
    folder = TOOLS / "python-build-standalone"
    archive = download(pins["tarball"]["url"], folder / pins["tarball"]["file"], pins["tarball"]["sha256"])
    unpacked = folder / "unpacked"
    if (unpacked / "python" / pins["binary"]["path"]).is_file():
        return
    staging = Path(tempfile.mkdtemp(prefix="unpacking-", dir=folder))
    try:
        unpack_tar(archive, staging)
        shutil.rmtree(unpacked, ignore_errors=True)
        staging.rename(unpacked)                              # whole or not at all
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def fetch_windows() -> None:
    for name in ("python", "engine"):
        pins = PINS["windows"][name]["x64"]
        download(pins["url"], TOOLS / "windows" / pins["file"], pins["sha256"])


def fetch_inputs() -> None:
    pins = PINS["inputs"]
    archive = download(pins["url"], TOOLS / "dist" / pins["file"], pins["sha256"])
    sys.path.insert(0, str(REPO / "packaging"))
    import build_inputs                                     # noqa: E402  only now: it reads the workspace's paths
    count = build_inputs.unpack(archive, WORKSPACE, pins["sha256"])
    sys.stdout.write(f"{count} files of {archive.name} into {WORKSPACE}\n")
    font_home()


FONT_SUFFIXES = (".otf", ".ttf")


def font_home() -> None:
    """The fonts copied where the engine looks for them during development: fonts/home/ standing in for the user's
    home, laid out as on this system (geomaps/paths.py FONT_FOLDERS)."""
    sys.path.insert(0, str(REPO))
    from geomaps import paths                               # noqa: E402
    system = "win32" if sys.platform.startswith("win") else "darwin"
    folder = WORKSPACE.joinpath("fonts", "home", *paths.FONT_FOLDERS[system])
    folder.mkdir(parents=True, exist_ok=True)
    for font in sorted((WORKSPACE / "fonts" / "src").rglob("*")):
        if font.suffix in FONT_SUFFIXES and not (folder / font.name).is_file():
            shutil.copy2(font, folder / font.name)


FETCHES = {"engine": fetch_engine, "python": fetch_python, "windows": fetch_windows, "inputs": fetch_inputs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", nargs="*", choices=sorted(FETCHES), default=sorted(FETCHES))
    for name in parser.parse_args().what:
        FETCHES[name]()
        sys.stdout.write(f"{name}: ready\n")


if __name__ == "__main__":
    main()
