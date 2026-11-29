"""Reading and writing the GeoJSON files the program and its prep scripts make, and writing any file whole.

The prep scripts' outputs are listed by checksum in DATA-SOURCES.md, so a collection is written exactly as each
always was: `compact` for the files written without spaces, the default separators for the others.
"""
from __future__ import annotations

import contextlib
import json
from pathlib import Path

COMPACT = (",", ":")


def read_json(path: Path) -> object:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_features(path: Path) -> list:
    """The features of a GeoJSON FeatureCollection."""
    return read_json(path)["features"]


def write_collection(path: Path, features: list, compact: bool = True) -> None:
    """`features` as a FeatureCollection, in UTF-8 with the characters as they are."""
    write_json(path, {"type": "FeatureCollection", "features": features}, compact)


def write_json(path: Path, value: object, compact: bool = True) -> None:
    Path(path).write_text(json.dumps(value, ensure_ascii=False, separators=COMPACT if compact else None), encoding="utf-8")


@contextlib.contextmanager
def replaced(path: Path, draft: Path):
    """Yields `draft` to write `path` through: it takes the real name once the block ends without error, and is
    never left behind. A file is thus there whole or not at all, whatever stops the writing."""
    try:
        yield draft
        Path(draft).replace(path)
    finally:
        Path(draft).unlink(missing_ok=True)
