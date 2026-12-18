from dataclasses import dataclass
from typing import Literal, TypedDict
from uuid import UUID

from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post

from publishers.membership import Membership

# Contract: a publisher is named by its folder (feeds/<state>/<publisher>/): the comparison knows none by name.
Publisher = str
Level = Literal["local", "county", "state"]
LEVELS: tuple[Level, ...] = ("local", "county", "state")

# Contract: render.py words these. "extra" and "none" are the two sides of a membership only one publisher gives a person.
State = Literal["same", "differs", "extra", "none", "missing", "untracked", "noroster"]
DISAGREEING: frozenset[State] = frozenset({"differs", "missing"})

Field = Literal[
    "Person.contact_details: email", "Person.contact_details: voice", "Person.links", "Person.image",
    "Membership.valid_from", "Membership.valid_to",
    "Membership.partial_term_start_date", "Membership.partial_term_end_date",
    "Person.updated_at", "Membership.updated_at", "Membership.accurate_asof",
    "Person.reviews", "Membership.reviews", "Person.sourcing", "Membership.sourcing"]
PERSON_FIELDS: tuple[Field, ...] = (
    "Person.contact_details: email", "Person.contact_details: voice", "Person.links", "Person.image")
DATE_FIELDS: tuple[Field, ...] = (
    "Membership.valid_from", "Membership.valid_to", "Membership.partial_term_start_date", "Membership.partial_term_end_date")
ABOUT_FIELDS: tuple[Field, ...] = (
    "Person.updated_at", "Membership.updated_at", "Membership.accurate_asof",
    "Person.reviews", "Membership.reviews", "Person.sourcing", "Membership.sourcing")
COMPARED_FIELDS: frozenset[Field] = frozenset({
    "Person.contact_details: email", "Person.contact_details: voice", *DATE_FIELDS})

# Contract: render.py words these. "empty": given for others; "never": for nobody; "unfetched": we never asked.
FieldState = Literal["filled", "differs", "extra", "empty", "never", "unfetched", "absent"]


class Place(TypedDict):
    """A row of sample.tsv."""
    geoid: str
    ocdid: str
    name: str


@dataclass(frozen=True)
class Held:
    membership: Membership
    organization: Organization
    post: Post | None


@dataclass(frozen=True)
class Official:
    person: Person
    held: tuple[Held, ...]


Officials = dict[Publisher, list[Official]]


@dataclass(frozen=True)
class Value:
    text: str
    url: str = ""
    collected: str = ""
    note: str = ""


@dataclass(frozen=True)
class Vacancy:
    publisher: Publisher
    label: str
    organization_name: str
    count: int


@dataclass(frozen=True)
class Problem:
    place: str
    publisher: Publisher
    what: str


@dataclass(frozen=True)
class Cell:
    state: State
    title: str = ""
    held: Held | None = None


Line = tuple[Cell, ...]


@dataclass(frozen=True)
class FieldRow:
    name: str
    field: Field | Literal["district"]
    values: tuple[tuple[Value, ...], ...]
    states: tuple[FieldState, ...]


@dataclass(frozen=True)
class PersonRow:
    name: str
    lines: tuple[Line, ...]
    district: FieldRow | None
    publishers: int  # how many publishers list this person
    agreed: bool
    fields: tuple[FieldRow, ...]


@dataclass(frozen=True)
class Unfetched:
    fields: frozenset[Field]
    people: frozenset[UUID | None]


@dataclass(frozen=True)
class Statewide:
    titles: dict[Publisher, frozenset[str]]
    fields: dict[Publisher, frozenset[Field]]
    unfetched: dict[Publisher, Unfetched]


@dataclass(frozen=True)
class PlaceComparison:
    place: Place
    officials: Officials
    covered: dict[Publisher, bool]
    rows: tuple[PersonRow, ...]
    orgs: dict[Publisher, str]
    sources: dict[str, int]  # source page -> its number at this place
    match: int | None  # % of people every publisher with data agrees on; None below 2 publishers
    extra_people: dict[Publisher, int]  # people only this publisher lists; 0 when fewer than 2 publishers have data
    extra: dict[Publisher, dict[Field, int]]
    vacancies: tuple[Vacancy, ...]

    @property
    def publishers(self) -> tuple[Publisher, ...]:
        return tuple(self.officials)

    @property
    def compared(self) -> int:
        return sum(self.covered.values())
