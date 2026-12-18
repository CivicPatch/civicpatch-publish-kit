"""The types every other module speaks: publishers, records, and a place's comparison."""

from dataclasses import dataclass
from typing import Literal, TypedDict

# A publisher is named by its feed folder (feeds/<state>/<publisher>/): the comparison knows none by name.
Publisher = str
# Which government a place's officials serve, as civicpatch's roster comparisons name it; a feed folder per level.
Level = Literal["local", "county", "state"]
LEVELS: tuple[Level, ...] = ("local", "county", "state")

# Where one publisher's record stands against the others for the same person.
#   same: every publisher listing the person gives the same label   differs: any label differs, a missing
#   division included   missing: not listed, though the publisher uses that label (division aside) elsewhere in
#   the state   untracked: not listed, and the publisher never uses that label   noroster: no data for the place
State = Literal["same", "differs", "missing", "untracked", "noroster"]
AGREEING: frozenset[State] = frozenset({"same", "untracked", "noroster"})

# The Record fields the comparison counts, in update.v1's order.
Field = Literal["label", "source_url", "email", "phone", "url", "image", "start_date", "end_date"]
FIELDS: tuple[Field, ...] = ("label", "source_url", "email", "phone", "url", "image", "start_date", "end_date")
# The fields shown side by side per person (label has its own tables), and those whose values are compared: a
# link or picture differs between publishers as a matter of course, an email or a date should not.
DETAIL_FIELDS: tuple[Field, ...] = ("email", "phone", "url", "image", "start_date", "end_date", "source_url")
COMPARED_FIELDS: frozenset[Field] = frozenset({"email", "phone", "start_date", "end_date"})

# One publisher's value of one field for one person.
#   filled: has it   differs: has it, and another publisher has another   extra: the only one of several
#   publishers listing this person to have it   empty: lists the person, not the value, though it gives that field
#   for others   never: lists the person, and never gives that field for anyone   absent: doesn't list them
FieldState = Literal["filled", "differs", "extra", "empty", "never", "absent"]


@dataclass(frozen=True)
class Statewide:
    """What each publisher lists anywhere in the state: the measure for what it leaves out at one place."""
    labels: dict["Publisher", frozenset[str]]  # every label it uses, without its division (labels.without_division)
    fields: dict["Publisher", frozenset["Field"]]


class Place(TypedDict):
    """A row of sample.tsv."""
    geoid: str
    ocdid: str
    name: str


@dataclass(frozen=True)
class Record:
    """Contract: one membership, as civicpatch's source records (update.v1 Record) have it."""
    name: str
    label: str
    organization_name: str
    source_url: str = ""
    email: str = ""
    phone: str = ""
    url: str = ""
    image: str = ""
    start_date: str = ""
    end_date: str = ""


Feeds = dict[Publisher, list[Record]]  # every publisher compared, in column order; [] when it has no data


@dataclass(frozen=True)
class Problem:
    place: str
    publisher: Publisher
    what: str


@dataclass(frozen=True)
class Cell:
    state: State
    text: str  # the label as shown; empty when there is no record
    record: Record | None


@dataclass(frozen=True)
class FieldRow:
    field: Field
    values: tuple[str, ...]  # one per publisher, in column order; "" when it has none
    states: tuple[FieldState, ...]


@dataclass(frozen=True)
class PersonRow:
    name: str
    cells: tuple[Cell, ...]  # one per publisher, in column order
    publishers: int  # how many publishers list this person
    agreed: bool
    fields: tuple[FieldRow, ...] = ()  # the DETAIL_FIELDS any publisher fills for this person


@dataclass(frozen=True)
class PlaceComparison:
    place: Place
    publishers: tuple[Publisher, ...]  # the columns, in order
    feeds: Feeds
    covered: dict[Publisher, bool]
    rows: tuple[PersonRow, ...]
    orgs: dict[Publisher, str]  # the org most of a publisher's people are in
    sources: dict[str, int]  # source page -> its number at this place
    match: int | None  # % of people every publisher with data agrees on; None below 2 publishers
    extra_people: dict[Publisher, int]  # people only this publisher lists; 0 when fewer than 2 publishers have data
    extra: dict[Publisher, dict[Field, int]]  # per field, the values only this publisher gives (FieldState extra)

    @property
    def compared(self) -> int:
        return sum(self.covered.values())
