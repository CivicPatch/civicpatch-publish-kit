"""Reading publishers' feeds, as the working document's section 3 defines them: a `datapackage.json` whose
`updates` resource lists JSONL files oldest first. Pure: the server reads the files and calls these."""

import json
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

from jsonish import as_list, as_object, as_objects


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
        package = as_object(json.loads(datapackage))
    except json.JSONDecodeError as error:
        return Listing((), f"datapackage.json isn't JSON: {error.msg}")
    if package is None:
        return Listing((), "datapackage.json isn't a JSON object")
    for resource in as_objects(package.get("resources")):
        if resource.get("name") == "updates":
            path = resource.get("path")
            paths: list[object] = [path] if isinstance(path, str) else as_list(path) or []
            names = [p for p in paths if isinstance(p, str)]
            if not names or len(names) != len(paths):
                return Listing((), 'the "updates" resource lists no files')
            return Listing(tuple(names))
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
            event = as_object(json.loads(raw))
        except json.JSONDecodeError as error:
            found.append(Line(file, number, None, f"not JSON: {error.msg}"))
            continue
        found.append(Line(file, number, event, None if event is not None else "not a JSON object"))
    return tuple(found)


def feed_url_problem(url: str) -> str | None:
    """Why a feed address can't be read, or None: it must be a web address of a `datapackage.json`."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return "use an http or https address"
    if not parts.path.endswith("/datapackage.json"):
        return "use the address of the feed's datapackage.json"
    return None


def file_url(datapackage_url: str, path: str) -> str | None:
    """Where a listed file is: next to `datapackage.json`, never above it (the same rule as a folder)."""
    return urljoin(datapackage_url, path) if safe_path(path) else None


def feed_name(datapackage: str, fallback: str) -> str:
    """The feed's own `name`, which names its publisher here; the fallback when it has none."""
    try:
        package = as_object(json.loads(datapackage))
    except json.JSONDecodeError:
        return fallback
    name = package.get("name") if package is not None else None
    return name if isinstance(name, str) and name.strip() else fallback
