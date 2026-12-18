"""One place's comparison, decided once: who matches whom, each cell's state, the match %. Pure.

People are matched with civicpatch's own resolver (`shared`), so a name spelled differently is the same person.
"""
# shared ships without type information (no py.typed): its results are cast in `_resolve`, so nothing untyped
# leaves this file.
# pyright: reportMissingTypeStubs=false, reportUnknownVariableType=false

from collections import Counter
from typing import cast

from shared.schemas import Membership, Person
from shared.utils.name_utils import person_list_to_identities
from shared.utils.person_id_utils import resolve_people_ids

from labels import normal, without_division
from model import (
    AGREEING,
    COMPARED_FIELDS,
    DETAIL_FIELDS,
    FIELDS,
    Cell,
    Feeds,
    Field,
    FieldRow,
    FieldState,
    PersonRow,
    Place,
    PlaceComparison,
    Publisher,
    Record,
    State,
    Statewide,
)

Group = dict[Publisher, Record]


# Constraint: each known person has a membership here: the resolver ties nicknames ("Bob" for "Robert") only for people still on
# the roster, i.e. with a membership.
HELD = Membership(post_id="-", role_id="-", division_ocdid="-", role_label="-")


def _resolve(names: list[str], known: list[str]) -> list[int | None]:
    """For each name, the index of the known name it is the same person as, or None."""
    people = [Person(id=str(i), name=name, jurisdiction_ocdid="-", memberships=[HELD]) for i, name in enumerate(known)]
    resolutions = cast(list[dict[str, object]],
                       resolve_people_ids([{"name": n} for n in names], people, person_list_to_identities(people)))
    found = [cast(Person | None, r["person"]) for r in resolutions]
    return [None if p is None else int(p.id) for p in found]


def line_up(feeds: Feeds) -> list[Group]:
    """Each person once, with what every publisher that lists them says. Publishers are taken in order, each
    matched against the people already seen; one publisher never fills the same person twice."""
    groups: list[Group] = []
    for pub, records in feeds.items():
        known = [next(iter(g.values())).name for g in groups]
        matches = _resolve([s.name for s in records], known)
        for s, at in zip(records, matches):
            if at is not None and pub not in groups[at]:
                groups[at] = {**groups[at], pub: s}
            else:
                groups.append({pub: s})
    return groups


def publishers_in(feeds_by_place: dict[str, Feeds]) -> list[Publisher]:
    return list(dict.fromkeys(pub for feeds in feeds_by_place.values() for pub in feeds))


def labels_used(feeds_by_place: dict[str, Feeds]) -> dict[Publisher, frozenset[str]]:
    """Every label each publisher uses anywhere in the state, division aside: a clerk missing from a publisher
    that lists no clerks is "not tracked", not "missing"."""
    return {pub: frozenset(without_division(s.label) for feeds in feeds_by_place.values() for s in feeds.get(pub, []))
            for pub in publishers_in(feeds_by_place)}


def offered(feeds_by_place: dict[str, Feeds]) -> dict[Publisher, frozenset[Field]]:
    """The fields each publisher fills for anyone: the rest it never offers."""
    return {pub: frozenset(f for feeds in feeds_by_place.values() for s in feeds.get(pub, []) for f in FIELDS
                           if getattr(s, f))
            for pub in publishers_in(feeds_by_place)}


def statewide(feeds_by_place: dict[str, Feeds]) -> Statewide:
    return Statewide(labels=labels_used(feeds_by_place), fields=offered(feeds_by_place))


def cell(group: Group, pub: Publisher, covered: bool, tracked: frozenset[str]) -> Cell:
    if not covered:
        return Cell("noroster", "", None)
    mine = group.get(pub)
    if mine is None:
        named = frozenset(without_division(s.label) for s in group.values())
        state: State = "missing" if named & tracked else "untracked"
        return Cell(state, "", None)
    same = all(normal(s.label) == normal(mine.label) for s in group.values())
    return Cell("same" if same else "differs", mine.label, mine)


def same_value(field: Field, value: str) -> str:
    """The value as compared: a phone by its digits, anything else without case or edge spaces."""
    return "".join(ch for ch in value if ch.isdigit()) if field == "phone" else value.strip().lower()


def field_row(field: Field, group: Group, publishers: tuple[Publisher, ...],
              offers: dict[Publisher, frozenset[Field]]) -> FieldRow:
    values = tuple(getattr(group[p], field) if p in group else "" for p in publishers)
    filled = [v for v in values if v]
    conflict = field in COMPARED_FIELDS and len({same_value(field, v) for v in filled}) > 1

    def state(pub: Publisher, value: str) -> FieldState:
        if pub not in group:
            return "absent"
        if not value:
            return "empty" if field in offers.get(pub, frozenset()) else "never"
        if len(filled) == 1 and len(group) > 1:
            return "extra"
        return "differs" if conflict else "filled"

    return FieldRow(field, values, tuple(state(p, v) for p, v in zip(publishers, values)))


def person_row(group: Group, covered: dict[Publisher, bool], across: Statewide) -> PersonRow:
    publishers = tuple(covered)
    cells = tuple(cell(group, pub, covered[pub], across.labels.get(pub, frozenset())) for pub in publishers)
    fields = tuple(row for row in (field_row(f, group, publishers, across.fields) for f in DETAIL_FIELDS)
                   if any(row.values))
    return PersonRow(name=next(iter(group.values())).name, cells=cells, publishers=len(group),
                     agreed=all(c.state in AGREEING for c in cells), fields=fields)


def extra(rows: tuple[PersonRow, ...], publishers: tuple[Publisher, ...]) -> dict[Publisher, dict[Field, int]]:
    """Per publisher and field, how many values it alone gives for people another publisher also lists."""
    return {pub: {f: sum(1 for r in rows for fr in r.fields if fr.field == f and fr.states[i] == "extra")
                  for f in DETAIL_FIELDS}
            for i, pub in enumerate(publishers)}


def main_org(records: list[Record]) -> str:
    """The org most of a publisher's people at a place are in."""
    names = Counter(r.organization_name for r in records if r.organization_name)
    return names.most_common(1)[0][0] if names else ""


def number_sources(rows: list[PersonRow]) -> dict[str, int]:
    """1, 2, 3 … per distinct source page at a place, so a page every publisher cites reads 1 1 1."""
    pages = [c.record.source_url for r in rows for c in r.cells
             if c.record and c.record.source_url]
    return {url: n for n, url in enumerate(dict.fromkeys(pages), start=1)}


def compare_place(place: Place, feeds: Feeds, across: Statewide) -> PlaceComparison:
    publishers = tuple(feeds)
    covered: dict[Publisher, bool] = {pub: bool(feeds[pub]) for pub in publishers}
    rows = tuple(sorted((person_row(g, covered, across) for g in line_up(feeds)), key=lambda r: (r.agreed, r.name)))
    compared = sum(covered.values())
    match = round(100 * sum(r.agreed for r in rows) / len(rows)) if compared > 1 and rows else None
    return PlaceComparison(place=place, publishers=publishers, feeds=feeds, covered=covered, rows=rows,
                           orgs={pub: main_org(feeds[pub]) for pub in publishers},
                           sources=number_sources(list(rows)), match=match,
                           extra_people={pub: sum(1 for r in rows if r.publishers == 1 and r.cells[i].record)
                                         if compared > 1 else 0 for i, pub in enumerate(publishers)},
                           extra=extra(rows, publishers))
