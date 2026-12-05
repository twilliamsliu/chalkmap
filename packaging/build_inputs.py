#!/usr/bin/env python3
"""The build's inputs that are not in this repository, packed into one archive, and unpacked from it.

    python3 packaging/build_inputs.py pack --label 2026.12 [--out DIST]     one zip, from this workspace
    python3 packaging/build_inputs.py unpack ZIP [--into WORKSPACE] [--sha256 HEX]

The program needs data made from the agencies' downloads (prep/), the agencies' river zips its data pack holds, and its fonts.
None of them is in the repository; the workspace around it holds them (docs/DEVELOPMENT.md). This puts exactly what
packaging/build_mac.py and build_windows.py read from the workspace into one zip, with a list of every file and its
SHA-256 inside, so that anyone (and an automatic build) can build the program from the repository and that archive
alone. Unpacking checks every file against the list, and the archive against a checksum when one is given.

Everything in it is passed on by the program or its data packs, under the same terms: the government's open data under OGDL 1.0
with its sources in DATA-SOURCES.md, Natural Earth in the public domain, the fonts under the SIL Open Font License with
their licence files. Nothing a user adds (the elevation model) or nothing withheld (the faults) is in it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path, PurePosixPath

import build_mac as mac
from build_mac import REPO, WORKSPACE

LIST = "chalkmap-build-inputs.json"
ARCHIVE_NAME = "chalkmap-build-inputs-{label}.zip"      # published as the release build-inputs-{label}


def inputs(workspace: Path = WORKSPACE) -> list:
    """The workspace's files the builds read, as paths relative to the workspace."""
    found = [Path("data/work") / source for source in mac.DATA]
    found += [source.relative_to(WORKSPACE) for source in mac.RIVER_SOURCES]
    fonts = mac.FONTS.relative_to(WORKSPACE)
    for folder in mac.FONT_FOLDERS:
        found += [fonts / folder / file.name for file in sorted((workspace / fonts / folder).iterdir())
                  if file.suffix in mac.FONT_SUFFIXES or file.name in mac.LICENCE_NAMES]
    return sorted(found, key=lambda path: path.as_posix())


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def pack(out: Path, label: str, workspace: Path = WORKSPACE) -> Path:
    files = inputs(workspace)
    missing = [str(path) for path in files if not (workspace / path).is_file()]
    if missing:
        sys.exit("missing from the workspace:\n  " + "\n  ".join(missing))
    listed = {path.as_posix(): {"sha256": sha256_of(workspace / path), "size": (workspace / path).stat().st_size} for path in files}
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    target = out / ARCHIVE_NAME.format(label=label)
    target.unlink(missing_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr(LIST, json.dumps({"format": 1, "label": label, "program": version, "files": listed}, ensure_ascii=False, indent=1))
        for name in listed:
            archive.write(workspace / name, name)
    return target


def unpack(source: Path, into: Path, sha256: str | None = None) -> int:
    """Unpacks the archive's files into a workspace, each checked against the archive's list. Gives how many."""
    if sha256 and sha256_of(source) != sha256.lower():
        sys.exit(f"{source.name} is not the archive expected:\n  expected {sha256}\n  found    {sha256_of(source)}")
    with zipfile.ZipFile(source) as archive:
        listed = json.loads(archive.read(LIST))["files"]
        names = set(archive.namelist()) - {LIST}
        if names != set(listed):
            sys.exit(f"{source.name}: its files and its list differ: {sorted(names ^ set(listed))[:5]}")
        for name, entry in listed.items():
            parts = PurePosixPath(name).parts
            if PurePosixPath(name).is_absolute() or ".." in parts:
                sys.exit(f"{source.name}: a path outside the workspace: {name}")
            target = into.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with archive.open(name) as reading, open(target, "wb") as writing:
                for block in iter(lambda: reading.read(1 << 20), b""):
                    digest.update(block)
                    writing.write(block)
            if digest.hexdigest() != entry["sha256"]:
                target.unlink()
                sys.exit(f"{source.name}: {name} is not the file listed")
    return len(listed)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    packing = commands.add_parser("pack")
    packing.add_argument("--label", required=True, help="year.month, as the release it goes to")
    packing.add_argument("--out", type=Path, default=WORKSPACE / "dist")
    unpacking = commands.add_parser("unpack")
    unpacking.add_argument("archive", type=Path)
    unpacking.add_argument("--into", type=Path, default=WORKSPACE)
    unpacking.add_argument("--sha256")
    args = parser.parse_args()
    if args.command == "pack":
        args.out.mkdir(parents=True, exist_ok=True)
        sys.stdout.write(f"{pack(args.out.resolve(), args.label)}\n")
    else:
        sys.stdout.write(f"{unpack(args.archive, args.into.resolve(), args.sha256)} files into {args.into}\n")


if __name__ == "__main__":
    main()
