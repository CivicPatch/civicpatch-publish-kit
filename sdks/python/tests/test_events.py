from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from civicpatch_publisher.events import (
    RosterKey,
    changed_rosters,
    organization_roster,
    people_changes,
    roster_key,
)
from civicpatch_publisher.models import UPDATE, Agent, OrganizationRoster, Record

SOURCE = "https://demo.example"
SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
TACOMA = "ocd-jurisdiction/country:us/state:wa/place:tacoma/government"
COUNCIL = "City Council"
MONDAY = datetime(2026, 12, 7, 17, tzinfo=UTC)
TUESDAY = datetime(2026, 12, 8, 17, tzinfo=UTC)
WEDNESDAY = datetime(2026, 12, 9, 17, tzinfo=UTC)

JANE = Record(name="Jane Doe", label="Council Member, District 1", source_url="https://seattle.gov/doe")
BOB = Record(name="Bob Ray", label="Council Member, District 2", source_url="https://seattle.gov/ray")


def _roster(time: datetime, *records: Record, jurisdiction: str = SEATTLE) -> OrganizationRoster:
    return organization_roster(SOURCE, jurisdiction, COUNCIL, records, time)


def test_a_roster_is_a_valid_update():
    roster = _roster(MONDAY, JANE, BOB)
    assert UPDATE.validate_json(roster.model_dump_json(exclude_none=True)) == roster


def test_the_same_data_at_the_same_time_has_the_same_id():
    assert _roster(MONDAY, JANE, BOB).id == _roster(MONDAY, JANE, BOB).id


def test_a_roster_returning_to_an_earlier_state_gets_a_new_id():
    # Jane and Bob, then Jane alone, then both again: the third must not be a duplicate of the first.
    first, third = _roster(MONDAY, JANE, BOB), _roster(WEDNESDAY, JANE, BOB)
    assert first.id != third.id


def test_people_changes_are_a_valid_update_with_their_agent():
    change = people_changes(SOURCE, SEATTLE, [JANE.model_copy(update={"organization_label": COUNCIL})], MONDAY,
                            agent=Agent(type="human", id="staff-42"))
    assert UPDATE.validate_json(change.model_dump_json(exclude_none=True)) == change


def test_a_roster_refuses_records_that_name_an_organization():
    with pytest.raises(ValidationError):
        _roster(MONDAY, JANE.model_copy(update={"organization_label": COUNCIL}))


def test_a_roster_for_a_new_organization_counts_as_changed():
    assert changed_rosters({}, [_roster(MONDAY, JANE)]) == (_roster(MONDAY, JANE),)


def test_an_unchanged_roster_is_left_out_whatever_the_order_of_its_records():
    latest = {RosterKey(SEATTLE, COUNCIL): _roster(MONDAY, JANE, BOB).data}
    assert changed_rosters(latest, [_roster(TUESDAY, BOB, JANE)]) == ()


def test_a_roster_with_someone_gone_counts_as_changed():
    latest = {RosterKey(SEATTLE, COUNCIL): _roster(MONDAY, JANE, BOB).data}
    tuesday = _roster(TUESDAY, JANE)
    assert changed_rosters(latest, [tuesday]) == (tuesday,)


def test_a_changed_field_counts_as_changed():
    latest = {RosterKey(SEATTLE, COUNCIL): _roster(MONDAY, JANE).data}
    tuesday = _roster(TUESDAY, JANE.model_copy(update={"email": "jane.doe@seattle.gov"}))
    assert changed_rosters(latest, [tuesday]) == (tuesday,)


def test_the_same_organization_name_in_another_place_is_another_roster():
    latest = {RosterKey(SEATTLE, COUNCIL): _roster(MONDAY, JANE).data}
    tacoma = _roster(TUESDAY, JANE, jurisdiction=TACOMA)
    assert roster_key(tacoma) == RosterKey(TACOMA, COUNCIL)
    assert changed_rosters(latest, [tacoma]) == (tacoma,)
