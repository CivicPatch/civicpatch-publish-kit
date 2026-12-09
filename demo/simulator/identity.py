"""Who each record is: civicpatch's own resolver (shared), so a name spelled differently is the same person."""
# shared ships without type information (no py.typed), and this module is the simulator's only use of it: its
# results are cast to types in `_resolve`, so nothing untyped leaves this file.
# pyright: reportMissingTypeStubs=false, reportUnknownVariableType=false

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

from shared.schemas import Person
from shared.utils.name_utils import person_list_to_identities
from shared.utils.person_id_utils import resolve_people_ids

# model imports this module, so its type is for the checker only.
if TYPE_CHECKING:
    from model import Update

# The resolver's Person needs a place; the simulation has one.
JURISDICTION = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"


def _resolve(names: list[str], known: list[Person]) -> list[Person | None]:
    """The known person each name resolves to, or None."""
    resolutions = cast(list[dict[str, object]],
                       resolve_people_ids([{"name": name} for name in names], known, person_list_to_identities(known)))
    return [cast(Person | None, resolution["person"]) for resolution in resolutions]


def identified(updates: list[Update]) -> list[Update]:
    """Each record renamed to the person it resolves to among those seen in earlier updates, and tagged with them."""
    from model import person_key

    known: list[Person] = []
    result: list[Update] = []
    for update in updates:
        # As people_derivation does: records with one name in one update are one person, resolved once.
        names = list(dict.fromkeys(record.name for record in update.records))
        who: dict[str, tuple[str, str]] = {}
        for name, person in zip(names, _resolve(names, known)):
            if person is not None:
                who[name] = (str(person.id), str(person.name))
                continue
            # Readable ids: the name, numbered when a second person has it.
            taken = {p.id for p in known}
            key, n = person_key(name), 2
            while key in taken:
                key, n = f"{person_key(name)} #{n}", n + 1
            known.append(Person(id=key, name=name, jurisdiction_ocdid=JURISDICTION))
            who[name] = (key, name)
        records = [replace(record, person=who[record.name][0], name=who[record.name][1]) for record in update.records]
        result.append(replace(update, records=tuple(records)))
    return result
