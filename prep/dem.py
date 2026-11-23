#!/usr/bin/env python3
"""Prepares the Ministry of the Interior's 20 m elevation model for the contour tracer.

    python3 prep/dem.py SOURCE.tif OUT/dem_20m.tif

The conversion itself is `geomaps.elevation.convert`, which the application also runs on a teacher's
own download. The source's SHA-256 is printed so the result can be traced back to the download.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geomaps.elevation import SourceError, convert          # noqa: E402


def main(arguments: list) -> int:
    if len(arguments) != 2:
        sys.stderr.write(__doc__)
        return 2
    try:
        report = convert(Path(arguments[0]), Path(arguments[1]))
    except SourceError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    total = report.width * report.height
    sys.stdout.write(f"{arguments[1]}: {report.width} x {report.height}, heights {report.lowest} to {report.highest} m, "
                     f"{report.missing / total:.1%} missing\nsource sha256 {report.source_sha256}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
