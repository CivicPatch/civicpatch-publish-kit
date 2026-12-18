from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal, cast

from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.contact import ContactDetail
from civic_schemas.shared.source import Source, SourceType
from pydantic import BaseModel, RootModel

from publishers.membership import Membership
from publishers.rosters import Roster

PLUMBING = frozenset({"id", "jurisdiction_id", "person_id", "organization_id", "post_id", "organization_classification"})
CONTAINERS = frozenset({"posts", "sourcing", "reviews", "metadata", "source_type"})
MODELS: dict[str, type[CivicModel]] = {
    "Organization": Organization, "Post": Post, "Person": Person, "Membership": Membership, "Source": Source}

Key = tuple[str, str]
Origin = Literal["all", "some", "ours", "publisher", "schema"]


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
        if name in PLUMBING | CONTAINERS - {"metadata"}:
            continue
        if _says_something(value, declared.default):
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


def _theirs(model: type[CivicModel]) -> type[CivicModel]:
    return next(m for m in model.__mro__ if issubclass(m, CivicModel) and m.__module__.startswith("civic_schemas"))


def _declared(model: type[CivicModel]) -> set[str]:
    return set(model.model_fields) - PLUMBING - CONTAINERS


def ours() -> set[Key]:
    return {(kind, name) for kind, model in MODELS.items() for name in _declared(model) - _declared(_theirs(model))}


def _origin(key: Key, publishers: list[Filled]) -> Origin:
    if key[1].startswith("metadata: "):
        return "publisher"
    if key in ours():
        return "ours"
    return "all" if all(key in mine.fields for mine in publishers) else "some"


def grouped(publishers: list[Filled]) -> dict[Origin, list[Key]]:
    found = {key for mine in publishers for key in mine.fields} | ours()
    named = {(kind, name.partition(":")[0]) for kind, name in found}
    unused = {(kind, name) for kind, model in MODELS.items() for name in _declared(model)} - named
    out: dict[Origin, list[Key]] = {"all": [], "some": [], "ours": [], "publisher": [], "schema": []}
    for key in sorted(found | unused, key=lambda key: (list(MODELS).index(key[0]), key[1])):
        out["schema" if key in unused else _origin(key, publishers)].append(key)
    return out


def collected(rosters: list[Roster]) -> dict[str, int]:
    words = (record.source_type for _, record in _records(rosters) if isinstance(record, Source))
    return dict(Counter(w.value if isinstance(w, SourceType) else w for w in words))
