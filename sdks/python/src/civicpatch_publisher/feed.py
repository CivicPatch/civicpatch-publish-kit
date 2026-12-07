"""A feed's files: what a run adds, what was sent before, and compaction. Text in, text out; no I/O.

The contract: a file listed in `path` never changes, and new updates go in a new file at the end of `path`.
"""

import hashlib
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from civicpatch_publisher.events import RosterKey, roster_key
from civicpatch_publisher.models import (
    UPDATE,
    Contributor,
    DataPackage,
    License,
    OrganizationRoster,
    PeopleChanges,
    RosterData,
    UpdatesResource,
)

FILE_HASH_LENGTH = 8
RUN_FILE_PATTERN = re.compile(r"^(\d{4}-\d{2})-\d{2}T\d{6}Z-[0-9a-f]{8}\.jsonl$")
MONTH_PATTERN = re.compile(r"^\d{4}-\d{2}$")


class FeedInfo(BaseModel):
    """What a publisher says about their feed; `datapackage.json` is built from it on every run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(pattern=r"^[a-z0-9._-]+$")
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    homepage: str = Field(min_length=1)
    contributors: tuple[Contributor, ...] = Field(min_length=1)
    licenses: tuple[License, ...] = ()


@dataclass(frozen=True)
class FeedWrite:
    """One new file, and the package that lists it. Write the file first, then the package."""

    file_name: str
    file_text: str
    package: DataPackage


def read_updates(text: str) -> tuple[OrganizationRoster | PeopleChanges, ...]:
    return tuple(UPDATE.validate_json(line) for line in text.splitlines() if line.strip())


def latest_rosters(updates: Iterable[OrganizationRoster | PeopleChanges]) -> dict[RosterKey, RosterData]:
    """Each organization's last roster, in feed order."""
    latest: dict[RosterKey, RosterData] = {}
    for update in updates:
        if isinstance(update, OrganizationRoster):
            latest[roster_key(update)] = update.data
    return latest


def to_jsonl(updates: Iterable[OrganizationRoster | PeopleChanges]) -> str:
    # Every line ends in a newline, so the files of one resource join into valid JSONL.
    return "".join(update.model_dump_json(exclude_none=True) + "\n" for update in updates)


def run_file_name(time: datetime, text: str) -> str:
    # The content hash keeps two runs in the same second from sharing a name.
    content_hash = hashlib.sha256(text.encode()).hexdigest()[:FILE_HASH_LENGTH]
    return f"{time.astimezone(UTC):%Y-%m-%dT%H%M%SZ}-{content_hash}.jsonl"


def package_for(info: FeedInfo, paths: Sequence[str]) -> DataPackage:
    return DataPackage(
        name=info.name,
        title=info.title,
        description=info.description,
        homepage=info.homepage,
        contributors=info.contributors,
        licenses=info.licenses,
        resources=(UpdatesResource(path=tuple(paths)),),
    )


def listed_paths(package: DataPackage | None) -> tuple[str, ...]:
    return () if package is None else package.resources[0].path


def next_feed(
    info: FeedInfo,
    package: DataPackage | None,
    updates: Sequence[OrganizationRoster | PeopleChanges],
    time: datetime,
) -> FeedWrite | None:
    if not updates:
        return None
    text = to_jsonl(updates)
    name = run_file_name(time, text)
    paths = listed_paths(package)
    if name in paths:
        raise ValueError(f"{name} is already in the feed; a listed file never changes")
    return FeedWrite(name, text, package_for(info, (*paths, name)))


def compact(
    info: FeedInfo, package: DataPackage, files: Mapping[str, str], month: str, now: datetime
) -> FeedWrite | None:
    """A finished month's run files joined into one, listed in their place. The old files stay where they are."""
    if not MONTH_PATTERN.match(month):
        raise ValueError(f"month must look like 2026-11, not {month!r}")
    if month >= f"{now.astimezone(UTC):%Y-%m}":
        raise ValueError(f"{month} isn't over yet")
    paths = listed_paths(package)
    joined = [path for path in paths if _run_file_month(path) == month]
    if not joined:
        return None
    name = f"{month}.jsonl"
    if name in paths:
        raise ValueError(f"{name} is already in the feed; a listed file never changes")
    first = paths.index(joined[0])
    kept = [path for path in paths if path not in joined]
    new_paths = (*kept[:first], name, *kept[first:])
    return FeedWrite(name, "".join(files[path] for path in joined), package_for(info, new_paths))


def _run_file_month(path: str) -> str | None:
    matched = RUN_FILE_PATTERN.match(path)
    return matched.group(1) if matched else None
