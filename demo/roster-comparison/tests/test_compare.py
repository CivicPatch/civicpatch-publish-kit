from compare import compare_place, number_sources, statewide
from model import Feeds, Place, Record

PLACE = Place(geoid="0600001", ocdid="ocd-division/country:us/state:ca/place:x", name="X")


def person(name: str, label: str, source: str = "", org: str = "City Council") -> Record:
    return Record(name=name, label=label, organization_name=org, source_url=source)


def compare(feeds: Feeds):
    """Three columns, as the folders would give them; a publisher left out of `feeds` has no data here."""
    every = {p: feeds.get(p, []) for p in ("creyton", "civicpatch", "jurisdictional")}
    return compare_place(PLACE, every, statewide({PLACE["ocdid"]: every}))


def test_same_person_spelled_differently_is_one_row():
    cmp = compare({"creyton": [person("Ana M. Silva", "Mayor")], "civicpatch": [person("Ana Silva", "Mayor")]})
    assert [r.publishers for r in cmp.rows] == [2]


def test_mayor_disagreement_differs():
    cmp = compare({"creyton": [person("Ana Silva", "Mayor")], "civicpatch": [person("Ana Silva", "Council Member")]})
    assert [c.state for c in cmp.rows[0].cells] == ["differs", "differs", "noroster"]
    assert cmp.match == 0


def test_a_missing_ward_differs():
    cmp = compare({"creyton": [person("Ana Silva", "Member")], "civicpatch": [person("Ana Silva", "Member, Ward 5")]})
    assert [c.state for c in cmp.rows[0].cells[:2]] == ["differs", "differs"]
    assert not cmp.rows[0].agreed


def test_labels_agree_case_and_spacing_aside():
    cmp = compare({"creyton": [person("Ana Silva", "Council Member, Ward 5")],
                   "civicpatch": [person("Ana Silva", "council member,  ward 5")]})
    assert cmp.rows[0].agreed


def test_a_post_missing_from_a_publisher_that_uses_that_label_elsewhere_is_missing():
    cmp = compare({"creyton": [person("Ana Silva", "Council Member, District 1"),
                               person("Bo Li", "Council Member, District 2")],
                   "civicpatch": [person("Ana Silva", "Council Member, District 1")]})
    bo = next(r for r in cmp.rows if r.name == "Bo Li")
    assert bo.cells[1].state == "missing" and not bo.agreed


def test_clerk_from_a_publisher_without_clerks_is_untracked():
    cmp = compare({"creyton": [person("Cal Clerk", "City Clerk"), person("Ana Silva", "Mayor")],
                   "civicpatch": [person("Ana Silva", "Mayor")]})
    clerk = next(r for r in cmp.rows if r.name == "Cal Clerk")
    assert clerk.cells[1].state == "untracked"
    assert clerk.agreed


def test_match_counts_only_publishers_with_data():
    cmp = compare({"creyton": [person("Ana Silva", "Mayor")], "civicpatch": [person("Ana Silva", "Mayor")]})
    assert (cmp.match, cmp.compared) == (100, 2)


def test_no_match_below_two_publishers():
    assert compare({"creyton": [person("Ana Silva", "Mayor")]}).match is None


def test_one_page_cited_by_everyone_numbers_1_1_1():
    page = "https://x.gov/council"
    cmp = compare({"civicpatch": [person("Ana Silva", "Mayor", page)],
                   "jurisdictional": [person("Ana Silva", "Mayor", page)]})
    assert number_sources(list(cmp.rows)) == {page: 1}


def with_fields(name: str, **fields: str) -> Record:
    return Record(name=name, label="Mayor", organization_name="City Council", **fields)


def test_a_value_only_one_publisher_gives_is_extra():
    cmp = compare({"creyton": [with_fields("Ana Silva", email="ana@x.gov")], "civicpatch": [with_fields("Ana Silva")]})
    email = next(f for f in cmp.rows[0].fields if f.field == "email")
    assert email.states == ("extra", "never", "absent")  # civicpatch gives no email for anyone
    assert cmp.extra["creyton"]["email"] == 1
    assert cmp.extra["civicpatch"]["email"] == 0


def test_phones_compare_by_digits_and_emails_without_case():
    cmp = compare({"creyton": [with_fields("Ana Silva", phone="(707) 555-0100", email="Ana@x.gov")],
                   "civicpatch": [with_fields("Ana Silva", phone="707.555.0100", email="ana@x.gov")]})
    assert {f.field: f.states[:2] for f in cmp.rows[0].fields} == {"phone": ("filled", "filled"),
                                                                    "email": ("filled", "filled")}


def test_different_start_dates_differ_but_links_never_do():
    cmp = compare({"creyton": [with_fields("Ana Silva", start_date="2022-12-01", url="https://a.gov")],
                   "civicpatch": [with_fields("Ana Silva", start_date="2020-12-01", url="https://b.gov")]})
    states = {f.field: f.states[0] for f in cmp.rows[0].fields}
    assert states == {"start_date": "differs", "url": "filled"}


def test_nobody_is_extra_when_only_one_publisher_lists_them():
    cmp = compare({"creyton": [with_fields("Ana Silva", email="ana@x.gov")], "civicpatch": [with_fields("Bo Chen")]})
    assert sum(cmp.extra["creyton"].values()) == 0


def test_people_only_one_publisher_lists_are_extra_people():
    cmp = compare({"creyton": [person("Ana Silva", "Mayor"), person("Cal Clerk", "City Clerk")],
                   "civicpatch": [person("Ana Silva", "Mayor"), person("Dee Ray", "Council Member")]})
    assert cmp.extra_people == {"creyton": 1, "civicpatch": 1, "jurisdictional": 0}


def test_no_extra_people_below_two_publishers():
    assert compare({"creyton": [person("Ana Silva", "Mayor")]}).extra_people["creyton"] == 0


def test_exact_match_agrees():
    cmp = compare({"creyton": [person("Ana Silva", "Mayor")], "civicpatch": [person("Ana Silva", "Mayor")],
                   "jurisdictional": [person("Ana Silva", "Mayor")]})
    assert [r.publishers for r in cmp.rows] == [3] and cmp.match == 100


def test_a_nickname_is_the_same_person():
    cmp = compare({"creyton": [person("William Smith", "Mayor")], "civicpatch": [person("Bill Smith", "Mayor")]})
    assert [r.publishers for r in cmp.rows] == [1 + 1]


def test_a_field_never_offered_is_told_apart_from_one_left_blank():
    others = [with_fields("Bo Li", email="bo@x.gov")]
    cmp = compare({"creyton": [with_fields("Ana Silva", email="ana@x.gov"), *others],
                   "civicpatch": [with_fields("Ana Silva"), *others],
                   "jurisdictional": [with_fields("Ana Silva")]})
    ana = next(r for r in cmp.rows if r.name == "Ana Silva")
    email = next(f for f in ana.fields if f.field == "email")
    assert email.states == ("extra", "empty", "never")
