from datetime import UTC, datetime

from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.shared.contact import ContactDetail
from civic_schemas.shared.review import Review, ReviewKind
from civic_schemas.shared.source import Source

from compare import Files, compare_place, statewide
from model import ABOUT_FIELDS, DATE_FIELDS, PERSON_FIELDS, FieldRow, Place, PlaceComparison, Unfetched, Value
from publishers.membership import Membership
from publishers.rosters import Roster, person_id, post_id, sourcing, web_url
from schema_table import MODELS

PLACE = Place(geoid="0600001", ocdid="ocd-jurisdiction/country:us/state:ca/place:x/government", name="X")
PUBLISHERS = ("creyton", "civicpatch", "jurisdictional")


def person(name: str, source_id: str = "", emails: tuple[str, ...] = (), phones: tuple[str, ...] = (), **more: object) -> Person:
    details = [ContactDetail(type="email", value=e) for e in emails] + [ContactDetail(type="voice", value=p) for p in phones]
    return Person.model_validate({"id": person_id("x", source_id or name), "name": name, "contact_details": details, **more})


def org(*held: tuple[Person, str], name: str = "City Council", vacant: tuple[Post, ...] = (), url: str = "",
        source_type: str = "unknown", **more: object) -> Roster:
    labels = dict.fromkeys(label for _, label in held)
    posts = [Post(label=label, maximum_memberships=sum(label == other for _, other in held)) for label in labels]
    organization = Organization(jurisdiction_id=PLACE["ocdid"], name=name, url=None, posts=[*posts, *vacant])
    page = web_url(url)
    cited = sourcing("x", "label", {"1": Source(source_name="X", source_type=source_type, source_url=page)} if page else {})
    return Roster(organization=organization, people=tuple({p.id: p for p, _ in held}.values()), memberships=tuple(
        Membership.model_validate({"person_id": p.id, "organization_id": organization.id, "label": label,
                                   "post_id": post_id(organization, label), "sourcing": cited, **more}) for p, label in held))


def compare(*files: list[Roster], unfetched: Unfetched | None = None) -> PlaceComparison:
    at_place: Files = {p: files[i] if i < len(files) else [] for i, p in enumerate(PUBLISHERS)}
    return compare_place(PLACE, at_place, statewide({PLACE["ocdid"]: at_place}, {"jurisdictional": unfetched} if unfetched else {}))


def lines(cmp: PlaceComparison, name: str = "Ana Silva") -> list[list[str]]:
    row = next(r for r in cmp.rows if r.name == name)
    return [[f"{c.state}:{c.title}" if c.title else c.state for c in line] for line in row.lines]


def row_of(cmp: PlaceComparison, field: str, name: str = "Ana Silva") -> FieldRow:
    return next(f for r in cmp.rows if r.name == name for f in r.fields if f.name == field)


ANA = person("Ana Silva")


def test_same_person_spelled_differently_or_by_a_nickname_is_one_row():
    for a, b in (("Ana M. Silva", "Ana Silva"), ("William Smith", "Bill Smith")):
        assert [r.publishers for r in compare([org((person(a), "Mayor"))], [org((person(b), "Mayor"))]).rows] == [2]


def test_different_titles_differ_and_the_same_agree():
    cmp = compare([org((ANA, "Mayor"))], [org((ANA, "City Clerk"))])
    assert lines(cmp) == [["differs:Mayor", "differs:City Clerk", "noroster"]] and cmp.match == 0
    same = compare([org((ANA, "Council Member"))], [org((ANA, "council  member"))])
    assert same.rows[0].agreed and (same.match, same.compared) == (100, 2)


def test_a_missing_district_is_no_difference_and_another_one_is():
    missing = compare([org((ANA, "Member"))], [org((ANA, "Member - Ward 5"))])
    assert missing.rows[0].agreed and missing.rows[0].district
    assert missing.rows[0].district.states == ("empty", "filled", "absent")
    other = compare([org((ANA, "Member, Ward 4"))], [org((ANA, "Member, Ward 5"))])
    assert not other.rows[0].agreed and lines(other) == [["same:Member", "same:Member", "noroster"]]


def test_a_person_with_no_district_anywhere_has_no_district_row():
    assert compare([org((ANA, "Mayor"))]).rows[0].district is None


def test_one_person_in_two_organizations_is_one_row_with_both_memberships():
    council, officers = org((ANA, "Member, Mayor")), org((ANA, "Member, Mayor"), name="City Officers")
    cmp = compare([org((ANA, "Mayor"))], [council, officers])
    assert lines(cmp) == [["differs:Mayor", "differs:Member, Mayor", "noroster"], ["none", "extra:Member, Mayor", "noroster"]]
    assert len(cmp.officials["civicpatch"]) == 1


def test_two_people_of_one_name_in_a_publisher_stay_two():
    twins = org((person("Ana Silva", "1"), "Mayor"), (person("Ana Silva", "2"), "City Clerk"))
    assert [r.publishers for r in compare([twins]).rows] == [1, 1]


def test_closest_is_first_the_same_title_across_every_publisher():
    both, combined, mayor = org((ANA, "Council Member"), (ANA, "Mayor")), org((ANA, "Member, Mayor")), org((ANA, "Mayor"))
    cmp = compare([both], [combined], [mayor])
    assert lines(cmp) == [["extra:Council Member", "none", "none"], ["differs:Mayor", "differs:Member, Mayor", "differs:Mayor"]]
    turned = compare([mayor], [combined], [both])
    assert lines(turned) == [["differs:Mayor", "differs:Member, Mayor", "differs:Mayor"], ["none", "none", "extra:Council Member"]]


def test_the_same_title_is_closer_than_the_same_words_in_another_order():
    cmp = compare([org((ANA, "Mayor, Member"))], [org((ANA, "Member, Mayor"), (ANA, "Mayor, Member"))])
    assert lines(cmp)[0] == ["same:Mayor, Member", "same:Mayor, Member", "noroster"]


def test_closest_is_then_the_most_words_in_common():
    cmp = compare([org((ANA, "City Clerk"), (ANA, "Council Member"))], [org((ANA, "Member"), (ANA, "Clerk"))])
    assert lines(cmp) == [["differs:City Clerk", "differs:Clerk", "noroster"], ["differs:Council Member", "differs:Member", "noroster"]]


def test_closest_is_then_the_same_district_then_the_order_listed():
    cmp = compare([org((ANA, "Member, Ward 1"), (ANA, "Member, Ward 2"))], [org((ANA, "Member, Ward 2"), (ANA, "Member, Ward 1"))])
    paired = [[c.held.membership.label if c.held else "" for c in line] for line in cmp.rows[0].lines]
    assert paired == [["Member, Ward 1", "Member, Ward 1", ""], ["Member, Ward 2", "Member, Ward 2", ""]]
    listed = compare([org((ANA, "A B"), (ANA, "A C"))], [org((ANA, "A D"), (ANA, "A E"))])
    assert lines(listed) == [["differs:A B", "differs:A D", "noroster"], ["differs:A C", "differs:A E", "noroster"]]


def test_what_is_left_on_both_sides_is_a_difference_and_on_one_side_extra():
    both = compare([org((ANA, "Mayor"), (ANA, "Treasurer"))], [org((ANA, "Mayor"), (ANA, "Clerk"))])
    assert lines(both) == [["same:Mayor", "same:Mayor", "noroster"], ["differs:Treasurer", "differs:Clerk", "noroster"]]
    one = compare([org((ANA, "Mayor"), (ANA, "Treasurer"))], [org((ANA, "Mayor"))])
    assert lines(one)[1] == ["extra:Treasurer", "none", "noroster"] and one.rows[0].agreed


def test_a_person_missing_from_a_publisher_that_uses_the_title_is_missing_else_untracked():
    clerk, bo = person("Cal Clerk"), person("Bo Li")
    cmp = compare([org((ANA, "Member, Ward 1"), (bo, "Member, Ward 2"), (clerk, "City Clerk"))], [org((ANA, "Member, Ward 1"))])
    assert lines(cmp, "Bo Li") == [["same:Member", "missing", "noroster"]]
    assert lines(cmp, "Cal Clerk") == [["same:City Clerk", "untracked", "noroster"]]
    assert {r.name: r.agreed for r in cmp.rows} == {"Ana Silva": True, "Bo Li": False, "Cal Clerk": True}
    assert cmp.extra_people == {"creyton": 2, "civicpatch": 0, "jurisdictional": 0}


def test_below_two_publishers_there_is_no_match_and_nobody_is_extra():
    cmp = compare([org((ANA, "Mayor"))])
    assert cmp.match is None and cmp.extra_people["creyton"] == 0


def test_one_page_cited_by_everyone_numbers_1_1_1():
    page = "https://x.gov/council"
    assert compare([org((ANA, "Mayor"), url=page)], [org((ANA, "Mayor"), url=page)]).sources == {page: 1}


def test_every_email_and_phone_is_compared_in_any_order():
    def both(a: Person, b: Person, field: str):
        return row_of(compare([org((a, "Mayor"))], [org((b, "Mayor"))]), field).states[:2]

    one, two = "a@x.gov", "b@x.gov"
    assert both(person("Ana Silva", emails=(one, two)), person("Ana Silva", emails=("B@x.gov", one)), "Person.contact_details: email") == ("filled", "filled")
    assert both(person("Ana Silva", emails=(one, two)), person("Ana Silva", emails=(two,)), "Person.contact_details: email") == ("filled", "filled")
    assert both(person("Ana Silva", emails=("a.b@x.gov",)), person("Ana Silva", emails=("a-b@x.gov",)), "Person.contact_details: email") == ("differs", "differs")
    assert both(person("Ana Silva", phones=("(707) 555-0100",)), person("Ana Silva", phones=("707.555.0100",)), "Person.contact_details: voice") == ("filled", "filled")


def test_dates_are_compared_within_a_membership_never_across_a_persons_posts():
    vice, member = org((ANA, "Vice Mayor"), name="Officers", partial_term_start_date="2025"), org((ANA, "Member"), partial_term_start_date="2022")
    cmp = compare([vice, member], [org((ANA, "Member"), partial_term_start_date="2022")])
    assert row_of(cmp, "Membership.partial_term_start_date, Member").states[:2] == ("filled", "filled")
    assert row_of(cmp, "Membership.partial_term_start_date, Vice Mayor").values[0] == (Value("2025"),)
    cmp = compare([org((ANA, "Member"), partial_term_start_date="2022")], [org((ANA, "Member"), partial_term_start_date="2020")])
    assert row_of(cmp, "Membership.partial_term_start_date").states[:2] == ("differs", "differs") and cmp.rows[0].agreed


def test_a_value_only_one_publisher_gives_is_extra_and_a_link_never_differs():
    cmp = compare([org((person("Ana Silva", emails=("a@x.gov",), links=[{"url": "https://a.gov"}]), "Mayor"))],
                  [org((person("Ana Silva", links=[{"url": "https://b.gov"}]), "Mayor"))])
    assert row_of(cmp, "Person.contact_details: email").states == ("extra", "never", "absent")
    assert row_of(cmp, "Person.links").states == ("filled", "filled", "absent")
    assert (cmp.extra["creyton"]["Person.contact_details: email"], cmp.extra["civicpatch"]["Person.contact_details: email"]) == (1, 0)


def test_left_blank_never_offered_and_never_fetched_are_told_apart():
    bo, ana = (person("Bo Li", emails=("bo@x.gov",)), "Member"), person("Ana Silva", emails=("a@x.gov",))
    cmp = compare([org((ana, "Member"), bo)], [org((ANA, "Member"), bo)], [org((ANA, "Member"))],
                  unfetched=Unfetched(frozenset({"Person.contact_details: email"}), frozenset({ANA.id})))
    assert row_of(cmp, "Person.contact_details: email").states == ("extra", "empty", "unfetched")
    assert row_of(cmp, "Person.contact_details: email", "Bo Li").states == ("filled", "filled", "absent")
    cmp = compare([org((ana, "Member"), bo)], [org((ANA, "Member"), bo)], [org((ANA, "Member"))])
    assert row_of(cmp, "Person.contact_details: email").states == ("extra", "empty", "never")


def test_checks_and_the_dates_of_each_record_are_shown_and_never_counted():
    day, later = datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 9, tzinfo=UTC)
    review = Review(kind=ReviewKind.COMMENT, reviewer="Cy", reviewer_type="human_researched", created_at=day, field="name", code="confirmed")
    ana = person("Ana Silva", reviews=[review], updated_at=day, image={"url": "https://x.gov/a.jpg"})
    cmp = compare([org((ana, "Member"), accurate_asof=day, updated_at=later, url="https://x.gov/c")], [org((ANA, "Member"))])
    assert row_of(cmp, "Person.reviews").values[0] == (Value("Cy", "", "human_researched", "2026-12-01 name, confirmed"),)
    assert [row_of(cmp, f).values[0] for f in ("Person.updated_at", "Membership.updated_at", "Membership.accurate_asof")] == [
        (Value("2026-12-01"),), (Value("2026-12-09"),), (Value("2026-12-01"),)]
    shown = {row.field: row.states[0] for row in cmp.rows[0].fields}
    assert {f: state for f, state in shown.items() if f in ABOUT_FIELDS} == dict.fromkeys(
        ("Person.updated_at", "Membership.updated_at", "Membership.accurate_asof", "Person.reviews", "Membership.sourcing"), "filled")
    assert {f for f, n in cmp.extra["creyton"].items() if n} == {"Person.image"}


def test_every_field_compared_is_one_the_schema_or_our_subclass_has():
    for field in (*PERSON_FIELDS, *DATE_FIELDS, *ABOUT_FIELDS):
        record, _, name = field.partition(".")
        assert name.partition(":")[0] in MODELS[record].model_fields, field


def test_a_post_with_fewer_people_than_it_is_for_is_vacant():
    cmp = compare([org((ANA, "Mayor"), vacant=(Post(label="Member, Ward 2"), Post(label="Trustee", maximum_memberships=2)))])
    assert [(v.publisher, v.label, v.count) for v in cmp.vacancies] == [("creyton", "Member, Ward 2", 1), ("creyton", "Trustee", 2)]
