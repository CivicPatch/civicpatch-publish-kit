"""Per-publisher adapters: a raw CloudEvent body in, an Update out, or an error that flags it."""

from datetime import datetime

from jsonish import as_list, as_object
from model import SCRAPE, Adapter, Kind, RawUpdate, Record, Update

EMPOWERED = "empowered.vote"
DEMO = "demo.example"
SECONDS_PER_DAY = 86400
# Stands in for the app's organization matching: a label as a publisher writes it, to our organization.
ORGANIZATION_KEYS = {"Seattle City Council": "council", "Seattle Parks Board": "parks-board",
                     "Office of the Mayor": "mayor-office"}
ORGANIZATION_ROSTER = "org.civicpatch.organization_roster"
PEOPLE_CHANGES = "org.civicpatch.people_changes"
DATASCHEMA_V1 = "https://civicpatch.org/schemas/updates/v1.json"
TYPE_TO_KIND: dict[str, Kind] = {ORGANIZATION_ROSTER: "whole", PEOPLE_CHANGES: "changes"}


def _one(value: object, field: str) -> str:
    if isinstance(value, list):
        raise TypeError(f"{field} must be one value, not a list")
    return str(value)


def _organization(label: object) -> str:
    return ORGANIZATION_KEYS.get(str(label or ""), str(label or ""))


def day_of(time: object) -> int:
    """The simulation counts in days: a scenario's day number, or an RFC 3339 time as days since 1970."""
    text = str(time)
    if text.isdigit():
        return int(text)
    return int(datetime.fromisoformat(text).timestamp() // SECONDS_PER_DAY)


def _record(item: dict[str, object], name_field: str, organization_label: object) -> Record:
    end_date = item.get("end_date")
    name = item[name_field] if name_field in item or name_field == "name" else item["name"]
    return Record(
        name=str(name),
        labels=(_one(item["label"], "label"),),
        organization=_organization(item.get("organization_label") or organization_label),
        emails=() if item.get("email") is None else (_one(item["email"], "email"),),
        end_date=None if end_date is None else str(end_date),
    )


HUMAN = "human"
BOT = "bot"


def _is_human(agent: object) -> bool:
    if agent is None:
        return False
    fields = as_object(agent)
    if fields is None or fields.get("type") not in (HUMAN, BOT):
        raise TypeError("data.agent.type must be human or bot")
    return fields["type"] == HUMAN


def _record_object(item: object) -> dict[str, object]:
    fields = as_object(item)
    if fields is None:
        raise TypeError("a record is not an object")
    return fields


def _cloudevent(raw: RawUpdate, name_field: str) -> Update:
    body = raw.body
    if body.get("dataschema") != DATASCHEMA_V1:
        raise ValueError(f"unknown dataschema {body.get('dataschema')!r}")
    data = as_object(body["data"])
    if data is None:
        raise TypeError("data is not an object")
    items = as_list(data["records"])
    if items is None:
        raise TypeError("data.records is not a list")
    return Update(
        publisher=raw.publisher,
        id=raw.id,
        kind=TYPE_TO_KIND[str(body["type"])],
        subject=_organization(data["organization_label"]) if "organization_label" in data else str(body["subject"]),
        seen_at=day_of(body["time"]),
        records=tuple(_record(_record_object(item), name_field, data.get("organization_label")) for item in items),
        human=_is_human(data.get("agent")),
    )


def empowered_v1(raw: RawUpdate) -> Update:
    return _cloudevent(raw, "name")


def empowered_v2(raw: RawUpdate) -> Update:
    """After they renamed `name` to `full_name` without warning."""
    return _cloudevent(raw, "full_name")


ADAPTERS_V1: dict[str, Adapter] = {
    name: empowered_v1 for name in (SCRAPE, EMPOWERED, DEMO, "other.example", "z.example", "x.example", "y.example", *(f"p{i}.example" for i in range(1, 7)))
}
ADAPTERS_FIXED: dict[str, Adapter] = {**ADAPTERS_V1, EMPOWERED: empowered_v2}
