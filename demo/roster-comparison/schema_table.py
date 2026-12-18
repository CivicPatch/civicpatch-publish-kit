from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import cast

from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.contact import ContactDetail
from civic_schemas.shared.source import Source, SourceType
from pydantic import BaseModel, RootModel

from model import Field, Publisher
from publishers.rosters import Roster

PLUMBING = frozenset({"id", "jurisdiction_id", "person_id", "organization_id", "post_id", "organization_classification"})
RECORDS = ("Organization", "Post", "Person", "Membership", "Source")

Key = tuple[str, str]
ROW_OF: dict[Field, Key] = {
    "email": ("Person", "contact_details: email"), "phone": ("Person", "contact_details: voice"),
    "link": ("Person", "links"), "image": ("Person", "image"), "start": ("Membership", "partial_valid_from"),
    "term end": ("Membership", "partial_term_end_date"), "left": ("Membership", "partial_valid_to")}


@dataclass(frozen=True)
class Filled:
    records: dict[str, int]
    fields: dict[Key, int]


def _says_something(value: object, default: object) -> bool:
    if isinstance(value, RootModel):
        return bool(value.model_dump())
    if isinstance(value, BaseModel):
        return bool(value.model_dump(exclude_none=True, exclude_defaults=True))
    return value not in (None, "", [], {}) and value != default


def _names(name: str, value: object) -> Iterator[str]:
    if name == "contact_details" and isinstance(value, list):
        yield from {f"{name}: {d.type}" for d in cast(list[object], value) if isinstance(d, ContactDetail)}
    elif name == "metadata" and isinstance(value, CivicModel):
        yield from (f"{name}: {key}" for key, said in (value.model_extra or {}).items() if said)
    else:
        yield name


def _filled(record: CivicModel) -> Iterator[str]:
    for name, declared in type(record).model_fields.items():
        value = getattr(record, name)
        if name in PLUMBING or name in ("posts", "sourcing", "reviews"):
            continue
        if _says_something(value, declared.default) and not (name == "source_type" and value == "unknown"):
            yield from _names(name, value)


def _records(rosters: list[Roster]) -> Iterator[tuple[str, CivicModel]]:
    for roster in rosters:
        main: list[CivicModel] = [roster.organization, *roster.people, *roster.memberships]
        yield from ((type(record).__name__, record) for record in (*main, *roster.organization.posts))
        for sourced in (roster.organization, *roster.people, *roster.memberships):
            yield from (("Source", source) for source in sourced.sourcing.sources.values())


def filled(rosters: list[Roster]) -> Filled:
    records, fields = Counter[str](), Counter[Key]()
    for kind, record in _records(rosters):
        records[kind] += 1
        fields.update((kind, name) for name in _filled(record))
    return Filled(records, fields)


def rows(by_publisher: dict[Publisher, Filled], always: Iterable[Key] = ()) -> list[Key]:
    found = {key for mine in by_publisher.values() for key in mine.fields} | set(always)
    return sorted(found, key=lambda key: (RECORDS.index(key[0]), key[1]))


def collected(rosters: list[Roster]) -> dict[str, int]:
    words = (record.source_type for _, record in _records(rosters) if isinstance(record, Source))
    return dict(Counter(w.value if isinstance(w, SourceType) else w for w in words))
