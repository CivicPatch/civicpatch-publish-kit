"""Reading publishers' feeds, as the working document's section 3 defines them: a `datapackage.json` whose
`updates` resource lists JSONL files oldest first. Pure: the server reads the files and calls these."""

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Listing:
    """The files a `datapackage.json` lists, or why it can't be read."""
    paths: tuple[str, ...]
    problem: str | None = None


@dataclass(frozen=True)
class Line:
    """One line of a feed file: an update, or why it isn't one."""
    file: str
    number: int
    event: dict[str, object] | None
    problem: str | None = None


def listed_files(datapackage: str) -> Listing:
    try:
        package: object = json.loads(datapackage)
    except json.JSONDecodeError as error:
        return Listing((), f"datapackage.json isn't JSON: {error.msg}")
    if not isinstance(package, dict):
        return Listing((), "datapackage.json isn't a JSON object")
    resources: object = package.get("resources")
    for resource in resources if isinstance(resources, list) else []:
        if isinstance(resource, dict) and resource.get("name") == "updates":
            path: object = resource.get("path")
            paths = [path] if isinstance(path, str) else path if isinstance(path, list) else []
            if not paths or not all(isinstance(p, str) for p in paths):
                return Listing((), 'the "updates" resource lists no files')
            return Listing(tuple(str(p) for p in paths))
    return Listing((), 'datapackage.json has no resource named "updates"')


def safe_path(path: str) -> bool:
    """A listed file must stay inside the publisher's folder."""
    parts = path.split("/")
    return path != "" and not path.startswith("/") and all(part not in ("", ".", "..") for part in parts)


def unread(listing: Listing, already_read: frozenset[str]) -> tuple[str, ...]:
    """The files to read now, in the feed's order: rule 2 means a new file is only ever added at the end."""
    return tuple(p for p in listing.paths if p not in already_read)


def lines(file: str, text: str) -> tuple[Line, ...]:
    """Every non-blank line of a feed file; a bad line is reported, and the rest still count (rule 3)."""
    found: list[Line] = []
    for number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        try:
            event: object = json.loads(raw)
        except json.JSONDecodeError as error:
            found.append(Line(file, number, None, f"not JSON: {error.msg}"))
            continue
        if not isinstance(event, dict):
            found.append(Line(file, number, None, "not a JSON object"))
            continue
        found.append(Line(file, number, {str(k): v for k, v in event.items()}))
    return tuple(found)
