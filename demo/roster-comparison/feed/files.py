"""Events as JSONL files: the bytes, the split by size, the name. Pure.

A listed file never changes, so a file's name is its day and a hash of its content."""

import hashlib
import json
from collections.abc import Iterable
from typing import cast

from feed.update_v1 import Json

# A file stays under what a reader fetches in one go (demo/simulator/server.py MAX_BYTES), with room to spare.
MAX_FILE_BYTES = 4_000_000


def jsonl(events: Iterable[Json]) -> str:
    return "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events)


def chunks(events: list[Json], max_bytes: int = MAX_FILE_BYTES) -> list[list[Json]]:
    """The events in files of at most `max_bytes` each, in order (an event larger than that gets a file alone)."""
    out: list[list[Json]] = []
    size = 0
    for event in events:
        line = len(jsonl([event]).encode())
        if not out or size + line > max_bytes:
            out.append([])
            size = 0
        out[-1].append(event)
        size += line
    return out


def file_name(time: str, events: list[Json]) -> str:
    """The day it was built, then a hash of its events, as the extension names its files."""
    return f"{time[:10]}-{hashlib.sha256(jsonl(events).encode()).hexdigest()[:16]}.jsonl"


def events_in(text: str) -> list[Json]:
    return [cast(Json, e) for e in map(json.loads, filter(str.strip, text.splitlines())) if isinstance(e, dict)]
