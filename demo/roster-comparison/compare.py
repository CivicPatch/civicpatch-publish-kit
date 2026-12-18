"""One place's comparison, decided once: who matches whom, each cell's state, the match %. Pure.

People are matched with civicpatch's own resolver (`shared`), so a name spelled differently is the same person.
"""
# shared ships without type information (no py.typed): its results are cast in `_resolve`, so nothing untyped
# leaves this file.
# pyright: reportMissingTypeStubs=false, reportUnknownVariableType=false

from collections import Counter
from dataclasses import replace
from itertools import combinations
from typing import cast

from shared.schemas import Membership, Person
from shared.utils.name_utils import person_list_to_identities
from shared.utils.person_id_utils import resolve_people_ids

from labels import normal, words_in_common
from model import (
    ABOUT_FIELDS,
    COMPARED_FIELDS,
    DATE_FIELDS,
    DISAGREEING,
    PERSON_FIELDS,
    Cell,
    Field,
    FieldRow,
    FieldState,
    Held,
    Line,
    Official,
    Officials,
    PersonRow,
    Place,
    PlaceComparison,
    Publisher,
    Statewide,
    Unfetched,
    Value,
)
from officials import HIGH, at_large, district_of, districts, officials, title_of, vacancies, values
from publishers.rosters import Roster

Group = dict[Publisher, Official]
Pairing = dict[Publisher, Held]
Files = dict[Publisher, list[Roster]]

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


def name_of(group: Group) -> str:
    return next(iter(group.values())).person.name


def line_up(everyone: Officials) -> list[Group]:
    """Each person once, with what every publisher that lists them says. Publishers are taken in order, each
    matched against the people already seen; one publisher never fills the same person twice."""
    groups: list[Group] = []
    for pub, listed in everyone.items():
        matches = _resolve([o.person.name for o in listed], [name_of(g) for g in groups])
        for official, at in zip(listed, matches):
            if at is not None and pub not in groups[at]:
                groups[at] = {**groups[at], pub: official}
            else:
                groups.append({pub: official})
    return groups


def _distance(a: Held, b: Held) -> tuple[bool, float, bool]:
    here, there = district_of(a), district_of(b)
    same_district = bool(here) and normal(here) == normal(there)
    other_title = normal(title_of(a)) != normal(title_of(b))
    return other_title, -words_in_common(title_of(a), title_of(b)), not same_district


def pair_up(group: Group) -> list[Pairing]:
    """Contract: the order agreed for "closest": the same title, then the most words in common, then the same
    district, then the order listed. What is left on both sides is paired all the same."""
    listed = [(pub, held) for pub, official in group.items() for held in official.held]
    pairings: list[Pairing] = [{pub: held} for pub, held in listed]
    at = list(range(len(listed)))
    candidates = [(i, j) for i, j in combinations(range(len(listed)), 2) if listed[i][0] != listed[j][0]]
    for i, j in sorted(candidates, key=lambda pair: _distance(listed[pair[0]][1], listed[pair[1]][1])):
        mine, theirs = at[i], at[j]
        if mine != theirs and not pairings[mine].keys() & pairings[theirs].keys():
            pairings[mine] = {**pairings[mine], **pairings[theirs]}
            at = [mine if where == theirs else where for where in at]
    return [pairings[where] for where in dict.fromkeys(at)]


def cell(pub: Publisher, pairing: Pairing, group: Group, covered: bool, tracked: frozenset[str]) -> Cell:
    titles = {normal(title_of(held)) for held in pairing.values()}
    if not covered:
        return Cell("noroster")
    if pub not in group:
        return Cell("missing" if titles & tracked else "untracked")
    if pub not in pairing:
        return Cell("none")
    held = pairing[pub]
    if len(titles) > 1:
        return Cell("differs", title_of(held), held)
    return Cell("extra" if len(pairing) == 1 and len(group) > 1 else "same", title_of(held), held)


def same_value(field: str, value: Value) -> str:
    if field == "phone":
        return "".join(ch for ch in value.text if ch.isdigit())
    return normal(value.text) if field == "district" else value.text.strip().lower()


def conflicting(field: str, several: list[tuple[Value, ...]]) -> bool:
    kept = [{same_value(field, v) for v in found} for found in several if found]
    return any(not (a <= b or b <= a) for a, b in combinations(kept, 2))


def unasked(field: Field, group: Group, across: Statewide) -> frozenset[Publisher]:
    return frozenset(pub for pub, official in group.items() if (never := across.unfetched.get(pub))
                     and field in never.fields and official.person.id in never.people)


def field_row(field: Field, name: str, listed: frozenset[Publisher], found: dict[Publisher, tuple[Value, ...]],
              publishers: tuple[Publisher, ...], across: Statewide) -> FieldRow:
    filled = [pub for pub in listed if found.get(pub)]
    conflict = field in COMPARED_FIELDS and conflicting(field, [found[pub] for pub in filled])

    def state(pub: Publisher) -> FieldState:
        if pub not in listed:
            return "absent"
        if not found.get(pub):
            return "empty" if field in across.fields.get(pub, frozenset()) else "never"
        if len(filled) == 1 and len(listed) > 1 and field not in ABOUT_FIELDS:
            return "extra"
        return "differs" if conflict else "filled"

    return FieldRow(name, field, tuple(found.get(pub, ()) for pub in publishers),
                    tuple([state(pub) for pub in publishers]))


def mark_unasked(row: FieldRow, never: frozenset[Publisher], publishers: tuple[Publisher, ...]) -> FieldRow:
    return replace(row, states=tuple(["unfetched" if pub in never and not found else state
                                      for pub, found, state in zip(publishers, row.values, row.states)]))


def date_rows(group: Group, pairings: list[Pairing], publishers: tuple[Publisher, ...], across: Statewide) -> list[FieldRow]:
    """Constraint: dates belong to a membership, so they are compared within a pairing, never across a person's posts."""
    def name(field: Field, pairing: Pairing) -> str:
        return field if len(pairings) == 1 else f"{field}, {title_of(next(iter(pairing.values())))}"

    return [field_row(field, name(field, pairing), frozenset(pairing),
                      {pub: values(field, group[pub].person, (held,)) for pub, held in pairing.items()}, publishers, across)
            for pairing in pairings for field in DATE_FIELDS]


def shown(field: Field, official: Official) -> tuple[Value, ...]:
    found = values(field, official.person, official.held)
    return tuple(v for v in found if v.text != HIGH) if field == "confidence" else found


def district_row(group: Group, publishers: tuple[Publisher, ...]) -> FieldRow | None:
    named = {pub: districts(official) for pub, official in group.items()}
    if not any(named.values()):
        return None
    conflict = conflicting("district", list(named.values()))
    whole = {pub for pub, official in group.items() if any(at_large(held.post) for held in official.held)}

    def state(pub: Publisher) -> FieldState:
        if pub not in group:
            return "absent"
        return ("differs" if conflict else "filled") if named[pub] else "empty"

    # Constraint: "at large" is shown, never compared: for civicpatch it can also mean the district isn't known.
    return FieldRow("district", "district",
                    tuple(named.get(pub, ()) or ((Value("at large"),) if pub in whole else ()) for pub in publishers),
                    tuple([state(pub) for pub in publishers]))


def person_row(group: Group, covered: dict[Publisher, bool], across: Statewide) -> PersonRow:
    publishers, pairings = tuple(covered), pair_up(group) or [Pairing()]
    lines: tuple[Line, ...] = tuple(
        tuple(cell(pub, pairing, group, covered[pub], across.titles.get(pub, frozenset())) for pub in publishers)
        for pairing in pairings)

    def rows(names: tuple[Field, ...]) -> list[FieldRow]:
        return [mark_unasked(field_row(f, f, frozenset(group), {pub: shown(f, o) for pub, o in group.items()}, publishers,
                                       across), unasked(f, group, across), publishers) for f in names]

    district = district_row(group, publishers)
    fields = [*rows(PERSON_FIELDS), *date_rows(group, pairings, publishers, across), *rows(ABOUT_FIELDS)]
    agreed = not any(c.state in DISAGREEING for line in lines for c in line)
    return PersonRow(name=name_of(group), lines=lines, district=district, publishers=len(group),
                     agreed=agreed and not (district and "differs" in district.states),
                     fields=tuple(row for row in fields if any(row.values)))


def by_publisher(files: dict[str, Files]) -> dict[Publisher, list[Official]]:
    out: dict[Publisher, list[Official]] = {}
    for at_place in files.values():
        for pub, rosters in at_place.items():
            out.setdefault(pub, []).extend(officials(rosters))
    return out


def statewide(files: dict[str, Files], unfetched: dict[Publisher, Unfetched]) -> Statewide:
    every: tuple[Field, ...] = (*PERSON_FIELDS, *DATE_FIELDS, *ABOUT_FIELDS)
    everyone = by_publisher(files)
    return Statewide(
        titles={pub: frozenset(normal(title_of(h)) for o in listed for h in o.held) for pub, listed in everyone.items()},
        fields={pub: frozenset(f for f in every if any(values(f, o.person, o.held) for o in listed))
                for pub, listed in everyone.items()},
        unfetched=unfetched)


def extra(rows: tuple[PersonRow, ...], publishers: tuple[Publisher, ...]) -> dict[Publisher, dict[Field, int]]:
    return {pub: {f: sum(1 for r in rows if any(fr.field == f and fr.states[i] == "extra" for fr in r.fields))
                  for f in (*PERSON_FIELDS, *DATE_FIELDS)}
            for i, pub in enumerate(publishers)}


def main_org(listed: list[Official]) -> str:
    names = Counter(name for o in listed for name in {h.organization.name for h in o.held})
    return names.most_common(1)[0][0] if names else ""


def source_urls(held: Held) -> list[str]:
    return list(dict.fromkeys(str(s.source_url) for s in held.membership.sourcing.sources.values() if s.source_url))


def number_sources(rows: tuple[PersonRow, ...]) -> dict[str, int]:
    """1, 2, 3 … per distinct source page at a place, so a page every publisher cites reads 1 1 1."""
    pages = [url for r in rows for line in r.lines for c in line if c.held for url in source_urls(c.held)]
    return {url: n for n, url in enumerate(dict.fromkeys(pages), start=1)}


def compare_place(place: Place, files: Files, across: Statewide) -> PlaceComparison:
    everyone: Officials = {pub: officials(rosters) for pub, rosters in files.items()}
    publishers = tuple(everyone)
    covered = {pub: bool(listed) for pub, listed in everyone.items()}
    rows = tuple(sorted((person_row(g, covered, across) for g in line_up(everyone)), key=lambda r: (r.agreed, r.name)))
    compared = sum(covered.values())
    alone = Counter(pub for r in rows if r.publishers == 1 for pub, c in zip(publishers, r.lines[0] if r.lines else ()) if c.held)
    return PlaceComparison(
        place=place, officials=everyone, covered=covered, rows=rows,
        orgs={pub: main_org(listed) for pub, listed in everyone.items()}, sources=number_sources(rows),
        match=round(100 * sum(r.agreed for r in rows) / len(rows)) if compared > 1 and rows else None,
        extra_people={pub: alone[pub] if compared > 1 else 0 for pub in publishers}, extra=extra(rows, publishers),
        vacancies=tuple(v for pub, rosters in files.items() for v in vacancies(pub, rosters)))
