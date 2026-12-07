"""Who each record is: civicpatch's own resolver (shared), so a name spelled differently is the same person."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from shared.schemas import Person
from shared.utils.name_utils import person_list_to_identities
from shared.utils.person_id_utils import resolve_people_ids

# model imports this module, so its type is for the checker only.
if TYPE_CHECKING:
    from model import Update

# The resolver's Person needs a place; the simulation has one.
JURISDICTION = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"


def identified(updates: list[Update]) -> list[Update]:
    """Each record renamed to the person it resolves to among those seen in earlier updates, and tagged with them."""
    from model import person_key  # noqa: PLC0415 - model imports this module

    known: list[Person] = []
    result: list[Update] = []
    for update in updates:
        # As people_derivation does: records with one name in one update are one person, resolved once.
        names = list(dict.fromkeys(record.name for record in update.records))
        resolutions = resolve_people_ids([{"name": name} for name in names], known, person_list_to_identities(known))
        who: dict[str, tuple[str, str]] = {}
        for name, resolution in zip(names, resolutions):
            person = resolution["person"]
            if person is not None:
                who[name] = (person.id, person.name)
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
