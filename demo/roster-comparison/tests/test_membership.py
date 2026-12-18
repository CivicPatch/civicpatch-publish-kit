import json
from uuid import UUID

import pytest
from civic_schemas.membership import Membership as CivicMembership
from pydantic import ValidationError

from publishers.membership import Membership

PERSON = UUID("77a70c90-61de-536d-b1a6-19050eeb1328")
BODY = UUID("c9784453-b89a-579d-998e-4c644d6baa7f")


def member(**dates: str) -> Membership:
    return Membership.model_validate({"person_id": PERSON, "organization_id": BODY, **dates})


@pytest.mark.parametrize(("date", "first_day"), [("2022", "2022-01-01"), ("2022-06", "2022-06-01"), ("2022-06-15", "2022-06-15")])
def test_a_date_is_kept_as_given_beside_its_first_day(date: str, first_day: str):
    written = json.loads(member(partial_valid_from=date, partial_term_end_date="2028-12").model_dump_json())
    assert (written["partial_valid_from"], written["valid_from"]) == (date, f"{first_day}T00:00:00Z")
    assert written["partial_term_end_date"] == "2028-12"


@pytest.mark.parametrize("dates", [{}, {"partial_valid_from": "2022"}, {"partial_valid_from": "2022-06", "partial_valid_to": "2022"},
                                   {"valid_from": "2022-06-15T09:30:00Z", "partial_term_end_date": "2026"}])
def test_civic_schemas_reads_this_and_writes_every_field_back(dates: dict[str, str]):
    ours = member(**dates)
    theirs = CivicMembership.model_validate_json(ours.model_dump_json())
    assert theirs.id == ours.id
    assert Membership.model_validate_json(theirs.model_dump_json()) == ours


def test_the_id_is_the_one_civic_schemas_gives_the_same_date():
    theirs = CivicMembership.model_validate({"person_id": PERSON, "organization_id": BODY, "valid_from": "2022"})
    assert member(partial_valid_from="2022").id == theirs.id


def test_a_scheduled_end_is_not_a_departure():
    assert member(partial_term_end_date="2028-12").valid_to is None


def test_an_end_known_only_to_the_year_the_person_started_is_accepted():
    ended = member(partial_valid_from="2022-06", partial_valid_to="2022")
    assert (ended.partial_valid_to, ended.valid_to) == ("2022", ended.valid_from)


def test_an_end_before_the_start_is_refused():
    with pytest.raises(ValidationError, match="before valid_from"):
        member(partial_valid_from="2022-06", partial_valid_to="2022-05")


@pytest.mark.parametrize("dates", [{"valid_from": "2023-01-01", "partial_valid_from": "2022"},
                                   {"valid_to": "2023-01-01", "partial_valid_to": "2022"}])
def test_a_partial_date_that_contradicts_the_full_one_is_refused(dates: dict[str, str]):
    with pytest.raises(ValidationError, match="not the same date"):
        member(**dates)


@pytest.mark.parametrize("dates", [{"partial_valid_from": "2022-02-30"}, {"partial_term_end_date": "next year"}])
def test_text_that_is_no_date_is_refused(dates: dict[str, str]):
    with pytest.raises(ValidationError):
        member(**dates)


def test_blank_dates_are_none():
    blank = member(partial_valid_from=" ", valid_to="", partial_valid_to=" ")
    assert (blank.valid_from, blank.partial_valid_from, blank.valid_to, blank.partial_valid_to) == (None, None, None, None)
