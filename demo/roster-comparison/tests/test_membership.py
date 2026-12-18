import json
from uuid import UUID

import pytest
from civic_schemas.membership import Membership as CivicMembership
from pydantic import ValidationError

from publishers.membership import Membership

PERSON = UUID("77a70c90-61de-536d-b1a6-19050eeb1328")
BODY = UUID("c9784453-b89a-579d-998e-4c644d6baa7f")
TERM = {"partial_term_start_date": "2022", "partial_term_end_date": "2026-12"}


def member(**dates: str) -> Membership:
    return Membership.model_validate({"person_id": PERSON, "organization_id": BODY, **dates})


def test_a_terms_dates_are_kept_as_given_and_say_nothing_of_joining_or_leaving():
    written = json.loads(member(**TERM).model_dump_json())
    assert {name: written[name] for name in TERM} == TERM
    assert (written["valid_from"], written["valid_to"]) == (None, None)


def test_civic_schemas_reads_this_with_the_same_id_and_writes_every_field_back():
    ours = member(valid_from="2018-12-04", **TERM)
    theirs = CivicMembership.model_validate_json(ours.model_dump_json())
    assert theirs.id == ours.id
    assert Membership.model_validate_json(theirs.model_dump_json()) == ours


@pytest.mark.parametrize("date", ["2022-02-30", "next year"])
def test_text_that_is_no_date_is_refused(date: str):
    with pytest.raises(ValidationError):
        member(partial_term_end_date=date)
