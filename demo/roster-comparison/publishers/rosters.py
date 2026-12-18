from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from civic_schemas.ids import generate_id, key_text
from civic_schemas.membership import Membership
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.shared.contact import ContactDetail, Link
from civic_schemas.shared.identifiers import Identifier, Identifiers
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.review import Review, ReviewKind
from civic_schemas.shared.source import Source, Sourcing
from pydantic import HttpUrl, TypeAdapter, ValidationError

from labels import DIVISION
from model import Publisher, Record

_HTTP_URL = TypeAdapter(HttpUrl)


@dataclass(frozen=True)
class Roster:
    organization: Organization
    people: tuple[Person, ...]
    memberships: tuple[Membership, ...]


Ocdid = str
RostersByJurisdiction = dict[Ocdid, list[Roster]]
Problems = dict[Ocdid, list[str]]


def person_id(publisher: Publisher, source_id: str) -> UUID:
    # Constraint: civic_schemas' derived id (name and state) is one id for two people who share a name.
    if not source_id:
        raise ValueError(f"{publisher} gives a person no id")
    return generate_id(f"{publisher}/person:{source_id}")


def identifiers(publisher: Publisher, id_type: str, *values: str) -> Identifiers:
    return Identifiers([Identifier(authority=publisher, id_type=id_type, value=v) for v in dict.fromkeys(values) if v])


def web_url(value: str) -> HttpUrl | None:
    # Constraint: civic_schemas reads a bare "ana.jpg" as the site https://ana.jpg.
    if not value.startswith(("http://", "https://")):
        return None
    try:
        return _HTTP_URL.validate_python(value)
    except ValidationError:
        return None


def links(*urls: HttpUrl | None) -> list[Link]:
    return [Link(url=url) for url in urls if url]


def email_detail(value: str) -> ContactDetail | None:
    try:
        return ContactDetail(type="email", value=value)
    except ValidationError:
        return None


def phone_detail(value: str) -> ContactDetail | None:
    return ContactDetail(type="voice", value=value) if value else None


def refused(field: str, value: str, kept: object, code: str = "invalid_value") -> list[Review]:
    if not value or kept is not None:
        return []
    return [Review(kind=ReviewKind.ISSUE, code=code, field=field, from_value=value)]


def _by_label(posts: Iterable[Post]) -> list[list[Post]]:
    found: dict[str, list[Post]] = {}
    for post in posts:
        found.setdefault(key_text(post.label), []).append(post)
    return list(found.values())


def one_per_label(posts: Iterable[Post]) -> list[Post]:
    # Constraint: civic_schemas refuses two posts with one label in an organization. `posts` has one per holder.
    return [_merged(same) for same in _by_label(posts)]


def _divisions_differ(posts: list[Post]) -> bool:
    return len({post.division_id for post in posts}) > 1


def _merged(posts: list[Post]) -> Post:
    found = list({(i.authority, i.id_type, i.value): i for post in posts for i in post.identifiers}.values())
    holds = {tuple(i.value for i in post.identifiers): post.maximum_memberships for post in posts}
    no_division = {"division_id": None, "classification": None} if _divisions_differ(posts) else {}
    return posts[0].model_copy(update={"identifiers": Identifiers(found), **no_division,
                                       "concurrent": all(post.concurrent for post in posts),
                                       "maximum_memberships": max(sum(holds.values()), len(posts))})


def division_conflicts(posts: Iterable[Post]) -> list[Review]:
    return [Review(kind=ReviewKind.ISSUE, code="conflicting_division", field="posts.division_id",
                   from_value=same[0].label) for same in _by_label(posts) if _divisions_differ(same)]


def post_id(organization: Organization, label: str) -> UUID | None:
    return next((p.id for p in organization.posts if key_text(p.label) == key_text(label)), None)


def full_date(text: str) -> datetime | None:
    # Constraint: valid_from stores "2022" as 2022-01-01, a day the source never gave.
    try:
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=UTC)
    except ValueError:
        return None


def as_written(**values: str | list[str]) -> Metadata | None:
    # Constraint: `valid_to` says the person has left; a source's end_date is often a term's scheduled end.
    written = {k: v for k, v in values.items() if v}
    return Metadata.model_validate(written) if written else None


def pages(*urls: HttpUrl | None) -> dict[str, Source]:
    return {f"page-{n}": Source(source_name=url.host or str(url), source_type="unknown", source_url=url)
            for n, url in enumerate((url for url in urls if url), start=1)}


def sourcing(publisher: Publisher, field: str, sources: dict[str, Source]) -> Sourcing:
    named = {f"{publisher}:{source_id}": source for source_id, source in sources.items()}
    return Sourcing(sources=named, fields={field: list(named)} if named else {})


def division_of_place(ocdid: str) -> str:
    return ocdid.replace("ocd-jurisdiction/", "ocd-division/").removesuffix("/government")


WHY = {"invalid_value": "not usable", "outside_place": "not in this place",
       "conflicting_division": "posts with this label name different divisions"}


def left_out(roster: Roster) -> list[str]:
    names = {p.id: p.name for p in roster.people}
    noted = [(roster.organization.name, r) for r in roster.organization.reviews]
    noted += [(p.name, r) for p in roster.people for r in p.reviews]
    noted += [(names[m.person_id], r) for m in roster.memberships for r in m.reviews]
    return [f"{name}: {review.field} {review.from_value!r}, {WHY.get(review.code or '', 'refused')}"
            for name, review in noted]


def refusals(by_jurisdiction: RostersByJurisdiction) -> Problems:
    return {ocdid: [line for roster in found for line in left_out(roster)] for ocdid, found in by_jurisdiction.items()}


def joined(*several: Problems) -> Problems:
    ocdids = dict.fromkeys(ocdid for problems in several for ocdid in problems)
    lines = {ocdid: [line for problems in several for line in problems.get(ocdid, [])] for ocdid in ocdids}
    return {ocdid: found for ocdid, found in lines.items() if found}


def _detail(person: Person, kind: str) -> str:
    return next((d.value for d in person.contact_details if d.type == kind), "")


def _whole_label(label: str, leadership: list[str]) -> str:
    extra = [title for title in leadership if title.lower() not in label.lower()]
    said, _, last = label.rpartition(", ")
    parts = [said, *extra, last] if DIVISION.fullmatch(last) else [label, *extra]
    return ", ".join(part for part in parts if part)


def _record(organization: Organization, person: Person, membership: Membership, leadership: list[str]) -> Record:
    source_url = next((s.source_url for s in membership.sourcing.sources.values() if s.source_url), None)
    dates = (membership.metadata.model_extra or {}) if membership.metadata else {}
    return Record(
        name=person.name, label=_whole_label(membership.label or "", leadership), organization_name=organization.name,
        source_url=str(source_url) if source_url else "", email=_detail(person, "email"),
        phone=_detail(person, "voice"), url=str(person.links[0].url) if person.links else "",
        image=str(person.image.url) if person.image else "",
        start_date=str(dates.get("start_date", "")), end_date=str(dates.get("end_date", "")))


def records(rosters: list[Roster]) -> list[Record]:
    out: list[Record] = []
    for roster in rosters:
        people = {p.id: p for p in roster.people}
        concurrent = {p.id for p in roster.organization.posts if p.concurrent}
        leadership: dict[UUID, list[str]] = {}
        for m in roster.memberships:
            if m.post_id in concurrent:
                leadership.setdefault(m.person_id, []).append(m.role or "")
        out += [_record(roster.organization, people[m.person_id], m, leadership.get(m.person_id, []))
                for m in roster.memberships if m.post_id not in concurrent]
    return out
