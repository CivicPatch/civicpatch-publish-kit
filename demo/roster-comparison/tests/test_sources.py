import json
from datetime import UTC, datetime
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError

import pytest

from publishers import civicpatch, creyton, jurisdictional
from publishers.rosters import BadRow, left_out

TODAY = "2026-12-18"
PLACE = "ocd-jurisdiction/country:us/state:ca/place:x/government"


def test_creyton_division_prefers_the_ocd_id():
    assert creyton.office_division({"division_type": "district", "name": "Seat 3",
                                  "ocd_division_id": "ocd-division/country:us/state:ca/place:x/district:3"}) == "District 3"
    assert creyton.office_division({"division_type": "municipality", "name": "X"}) == ""


CIVICPATCH_ROW: dict[str, object] = {
    "subject": PLACE, "name": "Ana Silva", "label": "Mayor", "organization_name": "Council", "source_urls": [],
    "source_labels": [], "emails": [], "phones": [], "urls": [], "other_names": [], "updated_at": None, "image": None, "start_date": None, "end_date": None, "person_id": "p1",
    "organization_id": "o", "post_id": "s", "role": "Mayor", "division": None, "division_ocdid": None}


def test_civicpatch_rosters_keep_only_the_places_given():
    assert set(civicpatch.rosters([CIVICPATCH_ROW, {**CIVICPATCH_ROW, "subject": f"{PLACE}/other"}], {PLACE})) == {PLACE}


def test_civicpatch_post_is_a_districts_the_whole_places_or_not_said():
    whole = "ocd-division/country:us/state:ca/place:x"
    district = {**CIVICPATCH_ROW, "division": "District 3", "division_ocdid": f"{whole}/council_district:3"}
    found = [civicpatch.post(PLACE, r) for r in (district, {**CIVICPATCH_ROW, "division_ocdid": whole}, CIVICPATCH_ROW)]
    assert [(p.classification and p.classification.value, p.division_id) for p in found] == [
        ("district", f"{whole}/council_district:3"), ("at_large", None), (None, None)]


def test_civicpatch_gives_every_contact_and_source_and_names_the_refused_ones():
    row = {**CIVICPATCH_ROW, "emails": ["not an email", "a@x.gov", "b@x.gov"], "phones": ["555-0100", "555-0101"],
           "urls": ["https://x.gov/1", "https://x.gov/2"], "source_urls": ["https://x.gov/a", "/b", "https://x.gov/c"],
           "source_labels": ["Mayor of X"], "other_names": ["Annie Silva"], "updated_at": datetime(2026, 12, 1, tzinfo=UTC)}
    [roster] = civicpatch.rosters([row], {PLACE})[PLACE]
    [person], [membership] = roster.people, roster.memberships
    assert [d.value for d in person.contact_details] == ["a@x.gov", "b@x.gov", "555-0100", "555-0101"]
    assert [str(link.url) for link in person.links] == ["https://x.gov/1", "https://x.gov/2"]
    assert [n.name for n in person.other_names] == ["Annie Silva"] and person.updated_at == row["updated_at"]
    assert [str(s.source_url) for s in membership.sourcing.sources_for("label")] == ["https://x.gov/a", "https://x.gov/c"]
    assert list(membership.sourcing.sources) == ["civicpatch:page-1", "civicpatch:page-2"]
    assert membership.metadata and membership.metadata.model_extra == {"labels": ["Mayor of X"]}
    assert left_out(roster) == [
        "Ana Silva: contact_details 'not an email', not usable", "Ana Silva: sourcing '/b', not usable"]


def test_civicpatch_post_with_no_label_leaves_the_membership_in_the_organization():
    [roster] = civicpatch.rosters([{**CIVICPATCH_ROW, "role": None, "label": None}], {PLACE})[PLACE]
    assert roster.organization.posts == [] and roster.memberships[0].post_id is None


def position(tenure: dict[str, object]) -> dict[str, object]:
    return {"id": 1, "label": "Mayor", "page_url": "https://jurisdictional.org/positions/1",
            "body": {"id": 9, "name": "City Council"},
            "current_tenure": {"person": {"id": 5, "full_name": "Ana Silva"}, **tenure}}


def test_jurisdictional_open_position_is_a_post_no_one_holds():
    open_position = {**position({}), "id": 2, "label": "Council Member", "current_tenure": None}
    empty_response: dict[str, object] = {"data": [], "count": 0}
    cached = jurisdictional.Cached(place=[], positions=[position({}), open_position, empty_response])
    [roster] = jurisdictional.rosters({PLACE: cached}, TODAY)[PLACE]
    assert [p.label for p in roster.organization.posts] == ["Mayor", "Council Member"]
    assert [m.post_id for m in roster.memberships] == [roster.organization.posts[0].id]


def test_jurisdictional_gives_the_check_date_the_councils_contacts_the_portraits_terms_and_its_ocd_ids():
    portrait = {"full": "https://x.gov/ana.jpg", "license": "public-domain-ca-gov", "attribution": "City of X"}
    holder = {"id": 5, "ocd_id": "ocd-person/1", "full_name": "Ana Silva", "portrait": portrait}
    cached = jurisdictional.Cached(place=[], positions=[position({"person": holder, "verified_on": "2026-10-22"})],
                                   bodies=[{"id": 9, "website_url": "https://x.gov/council", "phone": "555-0100"}])
    [roster] = jurisdictional.rosters({PLACE: cached}, TODAY)[PLACE]
    [person], [membership], council = roster.people, roster.memberships, roster.organization
    assert membership.accurate_asof == datetime(2026, 10, 22, tzinfo=UTC)
    assert (str(council.url), [d.value for d in council.contact_details]) == ("https://x.gov/council", ["555-0100"])
    assert person.image and (person.image.license, person.image.credit) == ("public-domain", "City of X")
    assert [(i.id_type, i.value) for i in person.identifiers] == [("person", "5"), ("ocd_id", "ocd-person/1")]


def test_jurisdictional_council_website_that_is_no_address_is_named():
    cached = jurisdictional.Cached(place=[], positions=[position({})], bodies=[{"id": 9, "website_url": "x.gov"}])
    [roster] = jurisdictional.rosters({PLACE: cached}, TODAY)[PLACE]
    assert roster.organization.url is None and left_out(roster) == ["City Council: url 'x.gov', not usable"]


def test_jurisdictional_council_with_no_holder_is_left_out():
    cached = jurisdictional.Cached(place=[], positions=[{**position({}), "current_tenure": None}])
    assert jurisdictional.rosters({PLACE: cached}, TODAY) == {}


def test_jurisdictional_cites_its_own_source_else_the_persons_page_never_the_positions():
    assert jurisdictional.source_url(position({"source_url": "https://x.gov/council"})) == "https://x.gov/council"
    assert jurisdictional.source_url(position({})) == "https://jurisdictional.org/people/5"
    assert jurisdictional.source_url(position({"person": {"full_name": "Ana Silva"}})) == ""


def test_creyton_cites_the_terms_sources_before_the_persons():
    evidence: dict[str, dict[str, object]] = {i: {"publisher": "X", "title": None, "url": f"https://x.gov/{i}",
                                                  "published_at": None, "accessed_at": None} for i in ("term", "person")}
    assert list(creyton.sources(evidence, "unknown; term", "person")) == ["term"]
    assert list(creyton.sources(evidence, None, "person")) == ["person"]
    assert creyton.sources(evidence, None, None) == {}


def test_jurisdictional_reads_wrapped_and_bare_rows():
    assert jurisdictional.data({"data": [{"id": 1}]}) == [{"id": 1}]
    assert jurisdictional.data({"data": {"id": 1}}) == [{"id": 1}]
    assert jurisdictional.data([{"id": 1}, "junk"]) == [{"id": 1}]


def test_jurisdictional_skips_a_place_it_does_not_have(tmp_path: Path):
    (tmp_path / "0614190").mkdir()
    (tmp_path / "0614190" / "jid.json").write_text('{"data": [], "meta": {"total_count": 0}}')
    jurisdictional.fetch("0614190", tmp_path)
    assert [f.name for f in (tmp_path / "0614190").iterdir()] == ["jid.json"]


def test_jurisdictional_state_fetch_reads_cities_only_and_passes_over_a_missing_record(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    sf = {"id": 2, "geoid": "0667000", "ocd_id": None, "governed_by_id": 9}
    city = {"id": 1, "geoid": "0600001", "ocd_id": "ocd-division/x"}
    census_place = {"id": 3, "geoid": "0600003", "ocd_id": None, "governed_by_id": None}
    answers: dict[str, object] = {
        "/jurisdictions?state=CA&level=place&per_page=500&page=1": {"data": [sf, city, census_place]},
        "/jurisdictions/9/bodies": [{"id": 90, "legislative_type": "council"}],
        "/jurisdictions/1/bodies": [],
        "/bodies/90/positions": {"data": [{"id": i, "current_tenure": {"person": {"id": i}}} for i in (5, 6)]},
        "/people/6": {"data": {"id": 6}}}
    asked: list[str] = []

    def get(url: str, path: Path) -> object:
        asked.append(url.removeprefix(jurisdictional.API))
        if asked[-1] not in answers:
            raise HTTPError(url, 404, "gone", Message(), None)
        return answers[asked[-1]]

    def cached_or_get(url: str, path: Path) -> object:
        return json.loads(path.read_text()) if path.exists() else get(url, path)

    monkeypatch.setattr(jurisdictional, "_get", cached_or_get)
    assert jurisdictional.fetch_state("ca", tmp_path) == ["0667000 person 5: HTTP 404"]
    assert asked == [*list(answers)[:2], "/bodies/90/positions", "/jurisdictions/1/bodies", "/people/5", "/people/6"]


def test_creyton_official_with_no_body_belongs_to_the_places_government():
    assert creyton.government_name({"municipal_type": "City", "name": "Vacaville"}) == "City of Vacaville"
    assert creyton.government_name({"municipal_type": None, "name": "Vacaville"}) == "Vacaville"


def test_division_from_ocd_id():
    assert creyton.division_text("ocd-division/country:us/state:ca/place:vacaville/council_district:3") == "District 3"
    assert creyton.division_text("ocd-division/country:us/state:ca/place:vacaville") == ""


def test_division_from_text():
    assert creyton.division_in("Vacaville City Council District 3") == "District 3"
    assert creyton.division_in("City Council") == ""


def test_creyton_division_with_no_id_is_none():
    assert creyton.division_ocdid(PLACE, "") is None


def test_civicpatch_division_of_a_kind_we_have_no_word_for_is_a_district_and_one_elsewhere_is_left_out():
    school, elsewhere = (f"ocd-division/country:us/state:ca/place:{p}" for p in ("x/school_zone:3", "y/ward:1"))
    rows = [{**CIVICPATCH_ROW, "person_id": "p1", "division_ocdid": school},
            {**CIVICPATCH_ROW, "person_id": "p2", "role": "Member", "division_ocdid": elsewhere}]
    [roster] = civicpatch.rosters(rows, {PLACE})[PLACE]
    assert [(p.classification and p.classification.value, p.division_id) for p in roster.organization.posts] == [
        ("district", school), (None, None)]
    assert left_out(roster) == [f"Council: posts.division_id {elsewhere!r}, not in this place"]


def test_civicpatch_bad_row_is_left_out_by_name():
    rows = [CIVICPATCH_ROW, {**CIVICPATCH_ROW, "person_id": None, "name": "Bo Li"}, {**CIVICPATCH_ROW, "name": None}]
    assert civicpatch.bad_rows(rows, {PLACE}) == [
        BadRow(PLACE, "Bo Li: no person_id", "o", "Council"), BadRow(PLACE, "p1: no name", "o", "Council")]
    [roster] = civicpatch.rosters(rows, {PLACE})[PLACE]
    assert [p.name for p in roster.people] == ["Ana Silva"]


def test_jurisdictional_bad_position_is_left_out_by_name():
    bad = [{**position({}), "id": 2, "label": ""}, {**position({}), "id": 3, "body": None},
           {**position({"person": {"id": None, "full_name": "Bo Li"}}), "id": 4}]
    cache = {PLACE: jurisdictional.Cached(place=[], positions=[position({}), *bad])}
    assert jurisdictional.bad_rows(cache) == [
        BadRow(PLACE, "position 2: no label", "9", "City Council"), BadRow(PLACE, "position 3: its body has no id or name", ""),
        BadRow(PLACE, "position 4: its holder has no id or name", "9", "City Council")]
    [roster] = jurisdictional.rosters(cache, TODAY)[PLACE]
    assert [p.name for p in roster.people] == ["Ana Silva"]


def test_jurisdictional_end_already_past_is_a_departure_and_one_to_come_a_terms_end():
    def ends(end: str) -> tuple[str | None, str | None, list[str]]:
        when = jurisdictional.tenure_dates({"start_date": "2022-01-03", "end_date": end}, TODAY)
        return when.left and when.left.date().isoformat(), when.term_end, [str(r.from_value) for r in when.reviews]

    assert [ends(e) for e in ("2026-12-17", "2025", "2026-12-18", "2026", "2028-11", "")] == [
        ("2026-12-17", None, []), (None, None, ["2025"]), (None, "2026-12-18", []), (None, "2026", []), (None, "2028-11", []), (None, None, [])]


def test_civicpatch_end_already_past_is_still_a_terms_end_because_civicpatch_lists_them_now():
    [roster] = civicpatch.rosters([{**CIVICPATCH_ROW, "start_date": "2020-11", "end_date": "2024-11"}], {PLACE})[PLACE]
    [membership] = roster.memberships
    assert (membership.partial_term_start_date, membership.valid_to, membership.partial_term_end_date) == ("2020-11", None, "2024-11")


def test_a_date_that_is_not_one_is_refused_by_name_and_the_row_kept():
    [roster] = civicpatch.rosters([{**CIVICPATCH_ROW, "start_date": "soon", "end_date": "2028"}], {PLACE})[PLACE]
    assert (roster.memberships[0].partial_term_start_date, roster.memberships[0].partial_term_end_date) == (None, "2028")
    assert left_out(roster) == ["Ana Silva: partial_term_start_date 'soon', not usable"]
