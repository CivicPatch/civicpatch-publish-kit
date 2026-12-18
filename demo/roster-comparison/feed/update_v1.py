"""Records to update.v1 CloudEvents: one organization roster per place and organization, as
`schema/update.v1.json` defines it, and the checks against that schema. Pure."""

import hashlib
import json
from dataclasses import dataclass, fields
from typing import Any, cast

from jsonschema import Draft202012Validator, ValidationError

from model import Publisher, Record

DATASCHEMA = "https://civicpatch.org/schemas/updates/v1.json"
ROSTER = "org.civicpatch.organization_roster"

Json = dict[str, object]
REQUIRED = ("name", "label", "source_url")


@dataclass(frozen=True)
class Built:
    events: list[Json]
    left_out: list[str]  # one line per record that can't be sent, and why


def record_json(record: Record) -> Json:
    """The record as update.v1 has it: empty fields left out."""
    return {f.name: getattr(record, f.name) for f in fields(record) if getattr(record, f.name)}


def record_from(item: object) -> Record | None:
    """A record out of an event, or None when it isn't one."""
    if not isinstance(item, dict):
        return None
    values = cast(Json, item)
    known = {f.name: values.get(f.name) for f in fields(Record)}
    text = {k: v.strip() if isinstance(v, str) else "" for k, v in known.items()}
    if not all(text[k] for k in REQUIRED):
        return None
    return Record(**text)


def event_id(publisher: Publisher, content: Json) -> str:
    """A hash of the event's content and time, as the extension makes it: the same roster sent twice keeps one id."""
    digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    return f"{publisher}-{digest[:32]}"


def roster(publisher: Publisher, source: str, subject: str, organization: str, records: list[Record],
           time: str) -> Json:
    """An organization roster; `source` names who sends it (the publisher's homepage)."""
    data: Json = {"organization_name": organization, "records": [record_json(r) for r in records]}
    return {"specversion": "1.0",
            "id": event_id(publisher, {"source": source, "subject": subject, "time": time, "data": data}),
            "source": source, "type": ROSTER, "subject": subject, "time": time, "dataschema": DATASCHEMA,
            "data": data}


def problem(record: Record) -> str:
    missing = [k for k in (*REQUIRED, "organization_name") if not getattr(record, k)]
    return f"no {', '.join(missing)}" if missing else ""


def build(publisher: Publisher, source: str, by_geoid: dict[str, list[Record]], subjects: dict[str, str],
          time: str) -> Built:
    """One roster per place (subject: its ocd-jurisdiction id, by GEOID) and organization, in a stable order."""
    events: list[Json] = []
    left_out: list[str] = []
    for geoid in sorted(by_geoid):
        by_org: dict[str, list[Record]] = {}
        for record in by_geoid[geoid]:
            if why := problem(record):
                left_out.append(f"{geoid} {record.name or '(no name)'}: {why}")
            else:
                by_org.setdefault(record.organization_name, []).append(record)
        for org in sorted(by_org):
            events.append(roster(publisher, source, subjects[geoid], org, by_org[org], time))
    return Built(events, left_out)


def schema_problems(validator: Draft202012Validator, event: Json) -> list[str]:
    """What schema/update.v1.json finds wrong with an event. jsonschema's types are partly unknown to pyright, so
    its errors are cast here, at the edge."""
    found = cast(list[ValidationError], list(validator.iter_errors(cast(Any, event))))  # pyright: ignore[reportUnknownMemberType]
    return [f"{event.get('subject')}: {error.message}" for error in found]
