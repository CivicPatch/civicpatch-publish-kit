from uuid import UUID

import pytest
from civic_schemas.membership import Membership
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.shared.image import Image

from publishers.rosters import (
    Roster,
    as_written,
    division_conflicts,
    email_detail,
    full_date,
    identifiers,
    left_out,
    one_per_label,
    pages,
    person_id,
    post_id,
    records,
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


def test_a_concurrent_post_joins_the_label_of_the_holders_other_post():
    organization = council(post("s1", "District 3"), Post(label="Vice Mayor", concurrent=True))
    person = Person(id=person_id("x", "p1"), name="Ana Silva")
    held = [Membership(person_id=person_id("x", "p1"), organization_id=organization.id, post_id=p.id, role=role, label=label)
            for p, role, label in zip(organization.posts, ("Council Member", "Vice Mayor"),
                                      ("Council Member, District 3", "Vice Mayor"))]
    assert [r.label for r in records([Roster(organization, (person,), tuple(held))])] == [
        "Council Member, Vice Mayor, District 3"]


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


def roster_of(person: Person, start: str = "", end: str = "") -> Roster:
    organization = council(post("s1"))
    membership = Membership(person_id=person.id or UUID(int=0), organization_id=organization.id, label="Council Member, Vice Mayor",
                            sourcing=sourcing("x", "label", pages(web_url("https://x.gov/council"))),
                            metadata=as_written(start_date=start, end_date=end))
    return Roster(organization, (person,), (membership,))


def test_a_record_has_the_whole_label_and_the_dates_as_written():
    roster = roster_of(Person(id=person_id("x", "p1"), name="Ana Silva"), "2022", "2028-11")
    [record] = records([roster])
    assert (record.name, record.label, record.organization_name, record.source_url) == (
        "Ana Silva", "Council Member, Vice Mayor", "X City Council", "https://x.gov/council")
    assert (record.start_date, record.end_date) == ("2022", "2028-11")
    assert roster.memberships[0].valid_to is None


def test_a_refused_value_is_a_review_on_the_person_and_is_named():
    email, image = email_detail("ana at x.gov"), web_url("img/ana.jpg")
    person = Person(id=person_id("x", "p1"), name="Ana Silva", image=Image(url=image) if image else None,
                    reviews=refused("contact_details", "ana at x.gov", email) + refused("image", "img/ana.jpg", image))
    roster = roster_of(person)
    assert left_out(roster) == [
        "Ana Silva: contact_details 'ana at x.gov', not usable", "Ana Silva: image 'img/ana.jpg', not usable"]
    assert [(r.email, r.image) for r in records([roster])] == [("", "")]
