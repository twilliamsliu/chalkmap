#!/usr/bin/env python3
"""Adds, lists and removes the data sets a teacher adds (`geomaps.packs`), from the command line.

    python3 prep/packs.py add [--accept-unverified] FILE_OR_FOLDER ...
    python3 prep/packs.py status
    python3 prep/packs.py remove elevation|rivers

Works on the same packs folder as the editor: the workspace's data/packs in development, or the one
CHALKMAP_PACKS names. Used to set up a development workspace from the agencies' downloads in data/raw.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geomaps import catalog, packs                             # noqa: E402


def main(arguments: list) -> int:
    folder = catalog.PATHS.packs
    if arguments[:1] == ["status"] and len(arguments) == 1:
        print(json.dumps(packs.statuses(folder, catalog.CARRIED_FOLDER), ensure_ascii=False, indent=1))
        return 0
    if arguments[:1] == ["add"] and len(arguments) > 1:
        accept = "--accept-unverified" in arguments
        sources = [Path(a) for a in arguments[1:] if a != "--accept-unverified"]
        outcome = packs.add(sources, folder, lambda what: None, catalog.VERSION, accept, catalog.CARRIED_FOLDER)
        print(json.dumps(outcome.as_json(), ensure_ascii=False, indent=1))
        return 1 if outcome.problems or outcome.unverified else 0
    if arguments[:1] == ["remove"] and len(arguments) == 2 and arguments[1] in packs.PACKS:
        try:
            print(packs.remove(folder, arguments[1], catalog.CARRIED_FOLDER))
        except (packs.IntakeError, OSError) as error:
            sys.stderr.write(f"{error}\n")
            return 1
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
