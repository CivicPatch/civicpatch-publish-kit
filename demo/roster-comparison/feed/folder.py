"""A feed folder on disk (`feeds/<state>/<publisher>/<level>/`): read its events, and add files to it. Never rewrites or
removes a listed file (the feed rules, demo/simulator/copy/03-sending.md)."""

import json
import sys
from pathlib import Path

from feed.files import chunks, events_in, file_name, jsonl
from feed.package import About, Credit, credit, datapackage, listed
from feed.update_v1 import Json
from model import Publisher


def read(folder: Path) -> list[Json]:
    """Every event the folder's `datapackage.json` lists, oldest file first; none when there is no feed yet."""
    package = folder / "datapackage.json"
    if not package.exists():
        return []
    return [e for name in listed(package.read_text()) for e in events_in((folder / name).read_text())]


def credited(folder: Path) -> Credit | None:
    """Who the folder's feed credits, or None when there is no feed yet."""
    package = folder / "datapackage.json"
    return credit(package.read_text()) if package.exists() else None


def append(folder: Path, publisher: Publisher, about: About, events: list[Json], time: str) -> list[Path]:
    """Writes `events` as new files (split by size) and lists them at the end of `datapackage.json`. The listing
    is rewritten last, so a run that fails part way leaves the feed as it was, plus an unlisted file."""
    package = folder / "datapackage.json"
    files = listed(package.read_text()) if package.exists() else []
    folder.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for chunk in chunks(events):
        name = file_name(time, chunk)
        if name in files:
            print(f"{folder / name} is already listed: left as it is", file=sys.stderr)
            continue
        (folder / name).write_text(jsonl(chunk))
        files.append(name)
        written.append(folder / name)
    package.write_text(json.dumps(datapackage(publisher, about, files), indent=2) + "\n")
    return written
