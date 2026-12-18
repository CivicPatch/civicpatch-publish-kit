"""A feed read back: the newest roster of each organization, and what a rerun has to add. Pure.

A later roster replaces an earlier one, and to say someone left a publisher sends a roster without them
(demo/simulator/copy/03-sending.md)."""

from dataclasses import astuple
from typing import cast

from feed.update_v1 import ROSTER, Json, record_from, roster
from model import Publisher, Record

Key = tuple[str, str]  # (subject, organization_name): one roster


def rosters(events: list[Json]) -> dict[Key, list[Record]]:
    """The newest roster of each place's organizations: a later event replaces an earlier one."""
    latest: dict[Key, list[Record]] = {}
    for event in events:
        data = event.get("data")
        if event.get("type") != ROSTER or not isinstance(data, dict):
            continue
        body = cast(Json, data)
        items = body.get("records")
        found = [r for r in map(record_from, cast(list[object], items) if isinstance(items, list) else []) if r]
        latest[(str(event.get("subject")), str(body.get("organization_name")))] = found
    return latest


def records_by_subject(events: list[Json]) -> dict[str, list[Record]]:
    """Each place's records, from the newest roster of each of its organizations."""
    out: dict[str, list[Record]] = {}
    for (subject, _), records in rosters(events).items():
        out.setdefault(subject, []).extend(records)
    return out


def same_people(a: list[Record], b: list[Record]) -> bool:
    return sorted(map(astuple, a)) == sorted(map(astuple, b))


def changes(publisher: Publisher, source: str, sent: list[Json], current: list[Json], time: str) -> list[Json]:
    """What to add to a feed that already holds `sent`: each roster that changed or is new, and an empty roster for
    an organization that is gone (the feed rules: "to tell us someone left, send a roster without them")."""
    before, now = rosters(sent), rosters(current)

    def changed(event: Json) -> bool:
        old = before.get(key(event))
        return old is None or not same_people(now[key(event)], old)

    gone = [roster(publisher, source, subject, org, [], time)
            for (subject, org), people in sorted(before.items()) if people and (subject, org) not in now]
    return [e for e in current if changed(e)] + gone


def key(event: Json) -> Key:
    data = event.get("data")
    org = cast(Json, data).get("organization_name") if isinstance(data, dict) else ""
    return str(event.get("subject")), str(org)
