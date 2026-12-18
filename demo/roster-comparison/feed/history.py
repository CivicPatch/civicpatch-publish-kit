from dataclasses import dataclass
from uuid import UUID

from civic_schemas.person import Person

from publishers.membership import Membership
from publishers.rosters import OrganizationKey, Reading, Roster, organization_key


def _emptied(roster: Roster) -> Roster:
    return Roster(organization=roster.organization.model_copy(update={"posts": []}), people=(), memberships=())


def updated(before: list[Roster], reading: Reading) -> list[Roster]:
    held = {(row.ocdid, row.holds) for row in reading.bad_rows if row.holds is not None}

    def stays(key: OrganizationKey) -> bool:
        ocdid, _ = key
        return ocdid not in reading.answered or key in held or (ocdid, "") in held

    last = {organization_key(r.organization): r for r in before}
    now = {organization_key(r.organization): r for found in reading.rosters.values() for r in found}
    lines = {**{key: _emptied(r) for key, r in last.items()},
             **{key: r for key, r in now.items() if not stays(key)},
             **{key: r for key, r in last.items() if stays(key)}}
    return [lines[key] for key in sorted(lines)]


@dataclass(frozen=True)
class Changes:
    joined: list[str]
    left: list[str]
    changed: list[str]


Listed = tuple[Person, tuple[Membership, ...]]


def _people(rosters: list[Roster]) -> dict[tuple[OrganizationKey, UUID | None], Listed]:
    return {(organization_key(r.organization), p.id): (p, tuple(m for m in r.memberships if m.person_id == p.id))
            for r in rosters for p in r.people}


def changes(before: list[Roster], after: list[Roster]) -> Changes:
    was, now = _people(before), _people(after)
    return Changes(joined=[p.name for key, (p, _) in now.items() if key not in was],
                   left=[p.name for key, (p, _) in was.items() if key not in now],
                   changed=[listed[0].name for key, listed in now.items() if key in was and was[key] != listed])
