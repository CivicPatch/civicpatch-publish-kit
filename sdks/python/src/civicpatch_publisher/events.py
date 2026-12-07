"""A publisher's data as updates, and which rosters changed since the last ones sent."""

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel

from civicpatch_publisher.models import (
    ORGANIZATION_ROSTER,
    PEOPLE_CHANGES,
    Agent,
    OrganizationRoster,
    PeopleChanges,
    PeopleChangesData,
    Record,
    RosterData,
)

UPDATE_ID_LENGTH = 32


@dataclass(frozen=True)
class RosterKey:
    jurisdiction: str
    organization_label: str


def update_id(type: str, subject: str, data: BaseModel, time: datetime) -> str:
    # The time is part of it: a roster that returns to an earlier state is a new update, not a duplicate.
    content = {"type": type, "subject": subject, "data": data.model_dump(mode="json", exclude_none=True),
               "time": time.isoformat()}
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:UPDATE_ID_LENGTH]


def organization_roster(
    source: str,
    jurisdiction: str,
    organization_label: str,
    records: Sequence[Record],
    time: datetime,
    agent: Agent | None = None,
) -> OrganizationRoster:
    data = RosterData(organization_label=organization_label, agent=agent, records=tuple(records))
    return OrganizationRoster(
        id=update_id(ORGANIZATION_ROSTER, jurisdiction, data, time),
        source=source,
        subject=jurisdiction,
        time=time,
        data=data,
    )


def people_changes(
    source: str,
    jurisdiction: str,
    records: Sequence[Record],
    time: datetime,
    agent: Agent | None = None,
) -> PeopleChanges:
    data = PeopleChangesData(agent=agent, records=tuple(records))
    return PeopleChanges(
        id=update_id(PEOPLE_CHANGES, jurisdiction, data, time),
        source=source,
        subject=jurisdiction,
        time=time,
        data=data,
    )


def roster_key(roster: OrganizationRoster) -> RosterKey:
    return RosterKey(jurisdiction=roster.subject, organization_label=roster.data.organization_label)


def changed_rosters(
    latest: Mapping[RosterKey, RosterData], new: Iterable[OrganizationRoster]
) -> tuple[OrganizationRoster, ...]:
    """The new rosters whose people differ from that organization's latest; the order of records doesn't count."""
    changed: list[OrganizationRoster] = []
    for roster in new:
        before = latest.get(roster_key(roster))
        if before is None or record_set(before.records) != record_set(roster.data.records):
            changed.append(roster)
    return tuple(changed)


def record_set(records: Iterable[Record]) -> frozenset[str]:
    # Compared as JSON, so a field we don't know still counts as a change.
    return frozenset(record.model_dump_json(exclude_none=True) for record in records)
