from datetime import UTC, datetime
from uuid import UUID

import pytest
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.shared.image import Image
from pydantic import ValidationError

from publishers.membership import Membership
from publishers.rosters import (
    BadRow,
    Roster,
    dates,
    division_conflicts,
    email_detail,
    full_date,
    identifiers,
    left_out,
    one_per_label,
    pages,
    person_id,
    post_id,
    problems,
    refused,
    sourcing,
    web_url,
)

PLACE = "ocd-jurisdiction/country:us/state:ca/place:x/government"


def post(source_id: str, label: str = "Council Member", holders: int = 1) -> Post:
    return Post(label=label, maximum_memberships=holders, identifiers=identifiers("x", "post", source_id))


def council(*posts: Post) -> Organization:
    return Organization(jurisdiction_id=PLACE, name="X City Council", url=None, posts=list(posts))


def test_a_persons_id_is_made_from_the_sources_own():
    assert person_id("x", "p1") == person_id("x", "p1")
    assert len({person_id("x", "p1"), person_id("x", "p2"), person_id("y", "p1")}) == 3
    with pytest.raises(ValueError):
        person_id("x", "")


def test_posts_sharing_a_label_are_one_post_for_as_many():
    [merged] = one_per_label([post("s1"), post("s2", "council  member")])
    assert merged.maximum_memberships == 2
    assert [i.value for i in merged.identifiers] == ["s1", "s2"]


def test_one_post_with_two_holders_is_a_post_for_two():
    assert [p.maximum_memberships for p in one_per_label([post("s1"), post("s1")])] == [2]


def test_a_post_for_five_stays_five_with_two_holders():
    assert [p.maximum_memberships for p in one_per_label([post("s1", holders=5), post("s1", holders=5)])] == [5]


def test_posts_sharing_a_label_but_not_a_division_keep_no_division_and_say_so():
    district = "ocd-division/country:us/state:ca/place:x/ward:"
    posts = [Post(label="Council Member", division_id=f"{district}{n}") for n in "12"]
    [merged] = one_per_label(posts)
    assert (merged.division_id, merged.maximum_memberships) == (None, 2)
    assert [(r.code, r.from_value) for r in division_conflicts(posts)] == [("conflicting_division", "Council Member")]
    assert division_conflicts(posts[:1]) == []


def test_a_post_is_found_by_its_label_however_spaced():
    organization = council(post("s1", "District 3"))
    assert post_id(organization, "district  3") == organization.posts[0].id
    assert post_id(organization, "District 4") is None


@pytest.mark.parametrize("value", ["", "ana.jpg", "img/ana.jpg", "local://ana.jpg", "https://"])
def test_not_a_web_address(value: str):
    assert web_url(value) is None


def test_only_a_full_date_becomes_a_date():
    found = full_date("2024-12-11")
    assert found is not None and found.isoformat() == "2024-12-11T00:00:00+00:00"
    assert [full_date(text) for text in ("", "2022", "2022-06", "2022-02-30")] == [None] * 4


def roster_of(person: Person) -> Roster:
    organization = council(post("s1"))
    membership = Membership(person_id=person.id or UUID(int=0), organization_id=organization.id, label="Council Member",
                            sourcing=sourcing("x", "label", pages(web_url("https://x.gov/council"))))
    return Roster(organization=organization, people=(person,), memberships=(membership,))


def test_a_terms_dates_stay_as_written_and_a_departure_before_the_start_is_refused():
    found = dates("2022-06-01", left="2021-01-01", term_start="2022", term_end="soon")
    assert (found.start, found.left, found.term_start, found.term_end) == (datetime(2022, 6, 1, tzinfo=UTC), None, "2022", None)
    assert [(r.field, r.from_value, r.code) for r in found.reviews] == [
        ("partial_term_end_date", "soon", "invalid_value"), ("valid_to", "2021-01-01", "before_start")]


def test_valid_from_and_valid_to_take_only_a_full_date():
    found = dates("2022", left="2024-06")
    assert (found.start, found.left) == (None, None)
    assert [(r.field, r.from_value) for r in found.reviews] == [("valid_from", "2022"), ("valid_to", "2024-06")]


def test_a_line_refuses_another_key_a_misspelled_field_and_a_membership_it_cannot_place():
    line = roster_of(Person(id=person_id("x", "p1"), name="Ana Silva")).model_dump(mode="json")
    assert Roster.model_validate(line).people[0].name == "Ana Silva"
    with pytest.raises(ValidationError, match="Extra inputs"):
        Roster.model_validate({**line, "publisher": "x"})
    with pytest.raises(ValidationError, match="people.emial"):
        Roster.model_validate({**line, "people": [{**line["people"][0], "emial": "ana@x.gov"}]})
    with pytest.raises(ValidationError, match="people.identifiers.vale"):
        Roster.model_validate({**line, "people": [{**line["people"][0], "identifiers": [
            {"authority": "x", "id_type": "person", "value": "1", "vale": "2"}]}]})
    with pytest.raises(ValidationError, match="not on this line"):
        Roster.model_validate({**line, "people": []})
    with pytest.raises(ValidationError, match="a post its organization doesn't have"):
        Roster.model_validate({**line, "memberships": [
            {**line["memberships"][0], "id": None, "post_id": str(person_id("x", "p9"))}]})


def test_a_bad_row_names_the_organization_it_holds_back():
    rows = [BadRow("a", "t-1: no title", "b1", "X City Council"), BadRow("a", "t-2: no body", ""), BadRow("b", "Bo: no current term")]
    assert problems(rows) == {
        "a": ["t-1: no title; X City Council not updated this run", "t-2: no body; every organization here not updated this run"],
        "b": ["Bo: no current term"]}


def test_a_refused_value_is_a_review_on_the_person_and_is_named():
    email, image = email_detail("ana at x.gov"), web_url("img/ana.jpg")
    person = Person(id=person_id("x", "p1"), name="Ana Silva", image=Image(url=image) if image else None,
                    reviews=refused("contact_details", "ana at x.gov", email) + refused("image", "img/ana.jpg", image))
    roster = roster_of(person)
    assert left_out(roster) == [
        "Ana Silva: contact_details 'ana at x.gov', not usable", "Ana Silva: image 'img/ana.jpg', not usable"]
    assert person.contact_details == [] and person.image is None
