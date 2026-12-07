import json
from typing import Any

import pytest
from pydantic import ValidationError

from civicpatch_publisher.models import (
    UPDATE,
    DataPackage,
    OrganizationRoster,
    PeopleChanges,
    Record,
    unknown_fields,
)

SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
DATASCHEMA = "https://civicpatch.org/schemas/updates/v1.json"
# Raw JSON as a publisher would send it, before validation.
JsonObject = dict[str, Any]

# The publisher guide's sample organization roster.
ROSTER: JsonObject = {
    "specversion": "1.0",
    "id": "ev-000123",
    "source": "https://example.org",
    "type": "org.civicpatch.organization_roster",
    "subject": SEATTLE,
    "time": "2026-12-01T17:00:00Z",
    "dataschema": DATASCHEMA,
    "data": {
        "organization_label": "Seattle City Council",
        "records": [
            {"name": "Jane Doe", "label": "Council Member, District 1", "email": "jane.doe@seattle.gov",
             "source_url": "https://www.seattle.gov/council/doe"},
            {"name": "Mia Lee", "label": "Council President, Position 8",
             "source_url": "https://www.seattle.gov/council/lee"},
        ],
    },
}

CHANGES: JsonObject = {
    **ROSTER,
    "id": "ev-000124",
    "type": "org.civicpatch.people_changes",
    "data": {
        "agent": {"type": "human", "id": "staff-42"},
        "records": [{"name": "Jane Doe", "label": "Council Member, District 1",
                     "organization_label": "Seattle City Council", "phone": "206-555-0100",
                     "source_url": "https://www.seattle.gov/council/doe"}],
    },
}


def _with_data(update: JsonObject, **data: Any) -> JsonObject:
    return {**update, "data": {**update["data"], **data}}


def test_the_guides_roster_validates_as_a_roster():
    assert isinstance(UPDATE.validate_python(ROSTER), OrganizationRoster)


def test_the_guides_people_changes_validate_as_people_changes():
    assert isinstance(UPDATE.validate_python(CHANGES), PeopleChanges)


def test_an_update_survives_a_round_trip_through_json():
    update = UPDATE.validate_python(ROSTER)
    assert UPDATE.validate_json(update.model_dump_json(exclude_none=True)) == update


def test_a_record_without_a_source_url_is_refused():
    with pytest.raises(ValidationError):
        Record.model_validate({"name": "Jane Doe", "label": "Council Member, District 1"})


def test_a_roster_record_naming_its_organization_is_refused():
    records = [{"name": "Jane Doe", "label": "Mayor", "organization_label": "Seattle City Council",
                "source_url": "https://www.seattle.gov/mayor"}]
    with pytest.raises(ValidationError, match="names its organization once"):
        UPDATE.validate_python(_with_data(ROSTER, records=records))


def test_people_changes_need_a_record():
    with pytest.raises(ValidationError):
        UPDATE.validate_python(_with_data(CHANGES, records=[]))


def test_an_empty_roster_is_allowed():
    assert UPDATE.validate_python(_with_data(ROSTER, records=[])).data.records == ()


@pytest.mark.parametrize("agent", [
    {"type": "bot", "id": "staff-42"},
    {"type": "bot", "name": "Ana Ruiz"},
    {"type": "human", "model": "claude-opus-5-5"},
    {"type": "robot"},
])
def test_agent_fields_must_match_its_type(agent: dict[str, str]):
    with pytest.raises(ValidationError):
        UPDATE.validate_python(_with_data(CHANGES, agent=agent))


@pytest.mark.parametrize("field, value", [
    ("time", "2026-12-01T17:00:00"),
    ("dataschema", "https://civicpatch.org/schemas/updates/v2.json"),
    ("subject", "Seattle"),
    ("specversion", "0.3"),
])
def test_an_envelope_breaking_the_format_is_refused(field: str, value: str):
    with pytest.raises(ValidationError):
        UPDATE.validate_python({**ROSTER, field: value})


def test_unknown_record_fields_are_kept_and_listed():
    record = Record.model_validate({"name": "Jane Doe", "label": "Mayor", "emial": "jane@seattle.gov",
                                    "source_url": "https://www.seattle.gov/mayor"})
    assert unknown_fields(record) == ("emial",)


def test_a_list_where_one_value_belongs_is_refused():
    with pytest.raises(ValidationError):
        Record.model_validate({"name": "Jane Doe", "label": "Mayor", "email": ["a@x.gov", "b@x.gov"],
                               "source_url": "https://www.seattle.gov/mayor"})


PACKAGE: JsonObject = {
    "name": "demo-officials",
    "title": "Demo officials feed",
    "description": "Seattle City Council and Mayor, checked against seattle.gov each night.",
    "homepage": "https://demo.example",
    "contributors": [{"title": "Data team", "email": "data@demo.example", "organization": "Demo"}],
    "licenses": [{"name": "CC0-1.0", "path": "https://creativecommons.org/publicdomain/zero/1.0/"}],
    "resources": [{"name": "updates", "format": "jsonl",
                   "path": ["2026-11-28T170000Z.jsonl", "2026-12-06T170000Z.jsonl"]}],
}


def test_the_example_package_validates():
    package = DataPackage.model_validate(PACKAGE)
    assert package.resources[0].path[-1] == "2026-12-06T170000Z.jsonl"


def test_a_package_without_a_license_is_allowed():
    assert DataPackage.model_validate({**PACKAGE, "licenses": []}).licenses == ()


@pytest.mark.parametrize("missing", ["title", "description", "homepage", "contributors", "resources"])
def test_a_package_missing_a_required_field_is_refused(missing: str):
    with pytest.raises(ValidationError):
        DataPackage.model_validate({k: v for k, v in PACKAGE.items() if k != missing})


def test_a_package_dumps_as_json_the_spec_accepts():
    dumped = json.loads(DataPackage.model_validate(PACKAGE).model_dump_json())
    assert dumped["resources"][0] == PACKAGE["resources"][0]
