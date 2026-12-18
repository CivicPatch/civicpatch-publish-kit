from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Self, cast
from uuid import UUID

from civic_schemas.ids import generate_id, key_text
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.contact import ContactDetail, Link
from civic_schemas.shared.dates import PartialDate
from civic_schemas.shared.identifiers import Identifier, Identifiers
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.review import Review, ReviewKind
from civic_schemas.shared.source import Source, SourceType, Sourcing
from pydantic import BaseModel, ConfigDict, HttpUrl, RootModel, TypeAdapter, ValidationError, model_validator

from model import Publisher
from publishers.membership import Membership

_HTTP_URL = TypeAdapter(HttpUrl)
_DATE: TypeAdapter[str] = TypeAdapter(PartialDate)


def _unknown_fields(value: object, at: str) -> Iterator[str]:
    # Constraint: civic_schemas keeps a misspelled field quietly, and Metadata takes any key on purpose.
    if isinstance(value, CivicModel) and not isinstance(value, Metadata):
        yield from (f"{at}.{name}" for name in value.unknown_fields())
    if isinstance(value, RootModel):
        yield from _unknown_fields(cast(RootModel[object], value).root, at)
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            yield from _unknown_fields(getattr(value, name), f"{at}.{name}" if at else name)
    elif isinstance(value, (list, tuple)):
        for item in cast(Iterable[object], value):
            yield from _unknown_fields(item, at)
    elif isinstance(value, dict):
        for item in cast(dict[str, object], value).values():
            yield from _unknown_fields(item, at)


class Roster(BaseModel):
    """Contract: one line of a publisher's file: an organization with its posts, and everyone in it now."""
    model_config = ConfigDict(extra="forbid", frozen=True)

    organization: Organization
    people: tuple[Person, ...]
    memberships: tuple[Membership, ...]

    @model_validator(mode="after")
    def check_whole(self) -> Self:
        if unknown := sorted(set(_unknown_fields(self, ""))):
            raise ValueError(f"not in civic_schemas: {', '.join(unknown)}")
        people, posts = {p.id for p in self.people}, {p.id for p in self.organization.posts}
        for m in self.memberships:
            if m.person_id not in people or m.organization_id != self.organization.id:
                raise ValueError(f"membership {m.id} names a person or an organization not on this line")
            if m.post_id is not None and m.post_id not in posts:
                raise ValueError(f"membership {m.id} names a post its organization doesn't have")
        return self


Ocdid = str
RostersByJurisdiction = dict[Ocdid, list[Roster]]
Problems = dict[Ocdid, list[str]]
OrganizationKey = tuple[Ocdid, str]


def organization_key(organization: Organization) -> OrganizationKey:
    # Constraint: the publisher's own id outlasts a new name; civic_schemas' derived id does not.
    own = next((i.value for i in organization.identifiers), "")
    return str(organization.jurisdiction_id), own or organization.name


@dataclass(frozen=True)
class BadRow:
    ocdid: Ocdid
    what: str
    holds: str | None = None  # Contract: an organization_key's second part; "" when the row doesn't say which; None holds nothing
    organization_name: str = ""


@dataclass(frozen=True)
class Reading:
    rosters: RostersByJurisdiction
    bad_rows: list[BadRow]
    answered: frozenset[Ocdid]  # Contract: the places it answered for: one it lists nobody in is here, one it failed on is not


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
    # Constraint: civic_schemas stores "2022" as 2022-01-01, a day the source never gave.
    try:
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=UTC)
    except ValueError:
        return None


def date_text(text: str) -> str | None:
    try:
        return _DATE.validate_python(text) if text else None
    except ValidationError:
        return None


@dataclass(frozen=True)
class Dates:
    start: datetime | None = None
    left: datetime | None = None
    term_start: str | None = None
    term_end: str | None = None
    reviews: list[Review] = field(default_factory=list[Review])


def dates(start: str = "", left: str = "", term_start: str = "", term_end: str = "") -> Dates:
    began, gone, term_began, ends = full_date(start), full_date(left), date_text(term_start), date_text(term_end)
    reviews = [*refused("valid_from", start, began), *refused("valid_to", left, gone),
               *refused("partial_term_start_date", term_start, term_began), *refused("partial_term_end_date", term_end, ends)]
    if began and gone and gone < began:
        gone, reviews = None, [*reviews, *refused("valid_to", left, None, "before_start")]
    return Dates(began, gone, term_began, ends, reviews)


def metadata(**values: str | list[str]) -> Metadata | None:
    written = {k: v for k, v in values.items() if v}
    return Metadata.model_validate(written) if written else None


# Constraint: our assumption, not the publisher's word; the page says so (render.py).
ASSUMED_SOURCE_TYPE = SourceType.AI


def pages(*urls: HttpUrl | None) -> dict[str, Source]:
    return {f"page-{n}": Source(source_name=url.host or str(url), source_type=ASSUMED_SOURCE_TYPE, source_url=url)
            for n, url in enumerate((url for url in urls if url), start=1)}


def sourcing(publisher: Publisher, field: str, sources: dict[str, Source]) -> Sourcing:
    named = {f"{publisher}:{source_id}": source for source_id, source in sources.items()}
    return Sourcing(sources=named, fields={field: list(named)} if named else {})


def division_of_place(ocdid: str) -> str:
    return ocdid.replace("ocd-jurisdiction/", "ocd-division/").removesuffix("/government")


WHY = {"invalid_value": "not usable", "outside_place": "not in this place",
       "conflicting_division": "posts with this label name different divisions",
       "before_start": "before the start date"}


def left_out(roster: Roster) -> list[str]:
    names = {p.id: p.name for p in roster.people}
    noted = [(roster.organization.name, r) for r in roster.organization.reviews]
    noted += [(p.name, r) for p in roster.people for r in p.reviews]
    noted += [(names[m.person_id], r) for m in roster.memberships for r in m.reviews]
    return [f"{name}: {review.field} {review.from_value!r}, {WHY.get(review.code or '', 'refused')}"
            for name, review in noted]


def held_back(row: BadRow) -> str:
    if row.holds is None:
        return row.what
    return f"{row.what}; {row.organization_name or 'every organization here'} not updated this run"


def problems(rows: Iterable[BadRow]) -> Problems:
    out: Problems = {}
    for row in rows:
        out.setdefault(row.ocdid, []).append(held_back(row))
    return out
