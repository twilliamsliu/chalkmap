"""The terms of use, and the record that this user has agreed to them.

The terms are `editor/terms.md`, beside the help; their first line says which version they are. Agreeing
writes `consent.json` (the version, when, and with which version of the program) and a copy of the terms
as they were agreed to, into the user's own folder for the program. Nothing of it leaves the computer.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

TERMS = Path(__file__).resolve().parent / "terms.md"
RECORD = "consent.json"
VERSION_LINE = re.compile(r"<!--\s*terms-version:\s*(\d{1,4})\s*-->")


def read(file: Path = TERMS) -> tuple:
    """(version, text) of the terms, the text without the line that numbers them. Raises ValueError on a file with no version."""
    text = file.read_text(encoding="utf-8")
    found = VERSION_LINE.match(text)
    if not found:
        raise ValueError(f"{file.name}: the first line must be <!-- terms-version: N -->")
    return int(found.group(1)), text[found.end():].lstrip("\n")


def status(folder: Path, version: int) -> dict:
    """Whether these terms, at this version, have been agreed to here: {"version", "accepted", "acceptedAt"}.

    A record that cannot be read counts as none: the terms are shown again, which is never wrong.
    """
    try:
        record = json.loads((folder / RECORD).read_text(encoding="utf-8"))
        agreed = record.get("termsVersion") == version
        return {"version": version, "accepted": agreed, "acceptedAt": record.get("acceptedAt") if agreed else None}
    except (OSError, ValueError, AttributeError):
        return {"version": version, "accepted": False, "acceptedAt": None}


def accept(folder: Path, version: int, text: str, app_version: str, now: datetime | None = None) -> dict:
    """Records that the terms at `version` were agreed to, with a copy of them. Gives the new status."""
    moment = (now or datetime.now().astimezone()).isoformat(timespec="seconds")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"terms-accepted-v{version}.md").write_text(text, encoding="utf-8")
    record = {"termsVersion": version, "acceptedAt": moment, "appVersion": app_version,
              "copy": f"terms-accepted-v{version}.md"}
    temporary = folder / (RECORD + ".tmp")
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(folder / RECORD)            # all of it or none: a record half written is never read
    return status(folder, version)
