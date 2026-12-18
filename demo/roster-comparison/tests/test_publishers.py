"""Each publisher's shell, on small hand-made sources of the real shape (raw data stays out of git): civicpatch's
Parquet, Creyton's workbook, jurisdictional's recorded responses. Each feed must pass update.v1, and a rerun must
write the same bytes except `time` and `id`."""

import json
import urllib.request
from pathlib import Path

import duckdb
import openpyxl
import pytest
from jsonschema import Draft202012Validator

from feed import files, update_v1
from model import Publisher, Record
from publishers import civicpatch, creyton, jurisdictional, rosters

VALIDATOR = Draft202012Validator(json.loads((Path(__file__).parents[3] / "schema" / "update.v1.json").read_text()))
GEOID = "0600001"
PLACE = "ocd-jurisdiction/country:us/state:ca/place:x/government"
OCDID_BY_GEOID = {GEOID: PLACE}
DISTRICT = "ocd-division/country:us/state:ca/place:x/council_district:3"
TIME, LATER = "2026-12-11T00:00:00Z", "2026-12-12T00:00:00Z"


def flat(by_jurisdiction: rosters.RostersByJurisdiction) -> dict[str, list[Record]]:
    assert [line for found in by_jurisdiction.values() for roster in found for line in rosters.left_out(roster)] == []
    return {ocdid: rosters.records(found) for ocdid, found in by_jurisdiction.items()}


def feed_of(publisher: Publisher, by_subject: dict[str, list[Record]], time: str) -> list[update_v1.Json]:
    events = update_v1.build(publisher, f"https://{publisher}.example", by_subject, time).events
    assert events and [p for e in events for p in update_v1.schema_problems(VALIDATOR, e)] == []
    return events


def without_time_and_id(events: list[update_v1.Json]) -> str:
    return files.jsonl({k: v for k, v in e.items() if k not in ("time", "id")} for e in events)


def assert_publishes(publisher: Publisher, by_subject: dict[str, list[Record]], again: dict[str, list[Record]]):
    first, second = feed_of(publisher, by_subject, TIME), feed_of(publisher, again, LATER)
    assert without_time_and_id(first) == without_time_and_id(second)
    assert files.jsonl(first) == files.jsonl(feed_of(publisher, again, TIME))


# ---- civicpatch: a folder of Parquet tables shaped like cdn.civicpatch.org/parquet ----------------------------

CIVICPATCH_TABLES = {
    "jurisdictions": f"""SELECT '{PLACE}' AS jurisdiction_ocdid, 'X' AS name, 'ca' AS state,
                                '{{"geoid": "{GEOID}", "url": "https://x.gov"}}' AS data""",
    "organizations": "SELECT 1 AS id, 'X City Council' AS name",
    "roles": "SELECT * FROM (VALUES (1, 'Mayor', 1), (2, 'Council Member', 2)) t(id, label, priority)",
    "posts": f"""SELECT * FROM (VALUES (1, 1, NULL), (2, 2, '{DISTRICT}'))
                 t(id, role_id, division_ocdid)""",
    "people": """SELECT * FROM (VALUES
                   (1, 'Ana Silva', ['https://x.gov/ana'], ['ana@x.gov'], ['555-0100'], [], NULL, ['Ana M. Silva'], TIMESTAMPTZ '2026-12-01 00:00:00Z'),
                   (2, 'Bo Li', ['https://x.gov/bo'], [], [], [], 'https://x.gov/bo.jpg', [], NULL))
                 t(id, name, source_urls, emails, phones, urls, image, other_names, updated_at)""",
    "memberships": f"""SELECT * FROM (VALUES
                   ('{PLACE}', 1, 1, 1, DATE '2022-12-01', NULL, '', NULL, ['Mayor']),
                   ('{PLACE}', 1, 2, 2, DATE '2024-12-01', DATE '2028-12-01', '', NULL, ['Council Member']),
                   ('{PLACE}', 1, 2, 1, DATE '2020-12-01', DATE '2022-12-01', '', TIMESTAMP '2022-12-01', []))
                 t(jurisdiction_ocdid, organization_id, person_id, post_id, start_date, end_date, label, closed_at,
                   source_labels)""",
}


def civicpatch_parquet(folder: Path) -> str:
    con = duckdb.connect()
    for table, select in CIVICPATCH_TABLES.items():
        (folder / table).mkdir()
        con.execute(f"COPY ({select}) TO '{folder / table / 'data.parquet'}' (FORMAT parquet)")
    return str(folder)


def test_civicpatch_parquet_becomes_a_valid_feed_and_reruns_the_same(tmp_path: Path):
    memberships, places = civicpatch.load(civicpatch_parquet(tmp_path))
    by_subject = flat(civicpatch.rosters(memberships, {PLACE}))
    assert sorted((r.name, r.label, r.email, r.start_date) for r in by_subject[PLACE]) == [
        ("Ana Silva", "Mayor", "ana@x.gov", "2022-12-01"), ("Bo Li", "Council Member, District 3", "", "2024-12-01")]
    assert civicpatch.websites(places, {PLACE}) == {PLACE: "https://x.gov"}
    assert_publishes("civicpatch", by_subject, flat(civicpatch.rosters(civicpatch.load(str(tmp_path))[0], {PLACE})))


# ---- Creyton: a workbook with the tabs and columns the module reads -------------------------------------------

CREYTON_COLUMNS = {
    "01_Jurisdiction": "jurisdiction_id geoid name municipal_type",
    "02_Division": "division_id division_type name ocd_division_id",
    "03_Body": "body_id name body_type official_url source_ids row_updated_at",
    "04_Office": "office_id jurisdiction_id body_id represented_division_id office_name office_type selection_method "
                 "term_length_years term_rule seats occupancy_status valid_from valid_to official_url",
    "05_Person": "person_id canonical_name given_name family_name email phone image_url aliases source_ids row_updated_at",
    "06_RoleTerm": "role_term_id jurisdiction_id person_id office_id body_id title selection_date valid_from valid_to "
                   "status confidence source_ids row_updated_at",
    "07_LeadershipRole": "leadership_id jurisdiction_id person_id office_id role_title role_type valid_from valid_to status source_ids "
                         "confidence row_updated_at",
    "08_SourceEvidence": "source_id publisher title url accessed_at published_at",
}
COUNCIL_OFFICE = {"jurisdiction_id": "j-x", "body_id": "b-council", "office_name": "Council Member",
                "office_type": "COUNCIL_MEMBER", "selection_method": "ELECTED_BY_DISTRICT", "seats": 1.0}
CREYTON_ROWS: dict[str, list[dict[str, object]]] = {
    "01_Jurisdiction": [{"jurisdiction_id": "j-x", "geoid": GEOID, "name": "X", "municipal_type": "City"}],
    "02_Division": [{"division_id": f"d-{n}", "division_type": "electoral_district", "name": f"X District {n}",
                     "ocd_division_id": f"ocd-division/country:us/state:ca/place:x-hyphenated/council_district:{n}"}
                    for n in (3, 4)],
    "03_Body": [{"body_id": "b-council", "name": "X City Council", "body_type": "CITY_COUNCIL",
                 "official_url": "https://x.gov/council", "source_ids": "s-roster"}],
    "04_Office": [{"office_id": "o-mayor", "jurisdiction_id": "j-x", "body_id": "b-council", "office_name": "Mayor",
                   "office_type": "MAYOR", "selection_method": "ELECTED_AT_LARGE", "term_length_years": "4.0",
                   "term_rule": "Four-year elected term."},
                  {**COUNCIL_OFFICE, "office_id": "o-d3", "represented_division_id": "d-3"},
                  {**COUNCIL_OFFICE, "office_id": "o-d4", "represented_division_id": "d-4", "occupancy_status": "VACANT"},
                  {"office_id": "o-clerk", "jurisdiction_id": "j-x", "office_name": "City Clerk"}],
    "05_Person": [{"person_id": "p-ana", "canonical_name": "Ana Silva", "email": "ana@x.gov", "source_ids": "s-roster",
                   "aliases": "Annie Silva; A. Silva"},
                  {"person_id": "p-bo", "canonical_name": "Bo Li", "phone": "555-0101", "source_ids": "s-roster",
                   "image_url": "https://x.gov/bo.jpg"},
                  {"person_id": "p-cy", "canonical_name": "Cy Ray", "source_ids": "s-roster"}],
    "06_RoleTerm": [{"role_term_id": "t-1", "jurisdiction_id": "j-x", "status": "CURRENT", "person_id": "p-ana",
                     "office_id": "o-mayor", "title": "Mayor", "body_id": "b-council",
                     "source_ids": "s-mayor; s-roster", "valid_from": "2022-12-01"},
                    {"role_term_id": "t-2", "jurisdiction_id": "j-x", "status": "CURRENT", "person_id": "p-bo",
                     "office_id": "o-d3", "title": "Council Member", "body_id": "b-council", "valid_from": "2024",
                     "valid_to": "2028-12"},
                    {"role_term_id": "t-3", "jurisdiction_id": "j-x", "status": "CURRENT", "person_id": "p-cy",
                     "office_id": "o-clerk", "title": "City Clerk"},
                    {"role_term_id": "t-4", "jurisdiction_id": "j-x", "status": "ENDED", "person_id": "p-bo",
                     "office_id": "o-mayor", "title": "Mayor", "body_id": "b-council"}],
    "07_LeadershipRole": [{"leadership_id": "l-1", "jurisdiction_id": "j-x", "person_id": "p-bo", "office_id": "o-d3", "role_title": "Vice Mayor",
                           "role_type": "VICE_MAYOR", "status": "CURRENT", "source_ids": "s-roster"},
                          {"leadership_id": "l-2", "jurisdiction_id": "j-x", "person_id": "p-ana", "office_id": "o-mayor", "role_title": "Mayor",
                           "role_type": "MAYOR", "status": "ACTIVE"}],
    "08_SourceEvidence": [{"source_id": "s-roster", "publisher": "City of X", "title": "City Council",
                           "url": "https://x.gov/council", "accessed_at": "2026-08-09", "published_at": "2026"},
                          {"source_id": "s-mayor", "publisher": "City of X", "url": "https://x.gov/mayor"}],
}


def creyton_workbook(path: Path) -> Path:
    book = openpyxl.Workbook()
    book.remove(book.active) if book.active else None
    for name, columns in CREYTON_COLUMNS.items():
        head = columns.split()
        sheet = book.create_sheet(name)
        sheet.append(head)
        for row in CREYTON_ROWS[name]:
            assert row.keys() <= set(head)
            sheet.append([row.get(column) for column in head])
        sheet.append([None] * len(head))
    book.save(path)
    return path


def test_creyton_workbook_becomes_a_valid_feed_and_reruns_the_same(tmp_path: Path):
    workbook = creyton_workbook(tmp_path / "factory.xlsx")
    by_subject = flat(creyton.rosters(creyton.load(workbook), OCDID_BY_GEOID))
    assert [(r.name, r.label, r.organization_name, r.source_url) for r in by_subject[PLACE]] == [
        ("Ana Silva", "Mayor", "X City Council", "https://x.gov/mayor"),
        ("Bo Li", "Council Member, Vice Mayor, District 3", "X City Council", "https://x.gov/council"),
        ("Cy Ray", "City Clerk", "City of X", "https://x.gov/council")]
    assert_publishes("creyton", by_subject, flat(creyton.rosters(creyton.load(workbook), OCDID_BY_GEOID)))


def creyton_council(tmp_path: Path) -> rosters.Roster:
    found = creyton.rosters(creyton.load(creyton_workbook(tmp_path / "factory.xlsx")), OCDID_BY_GEOID)[PLACE]
    return next(r for r in found if r.organization.name == "X City Council")


def test_creyton_leadership_is_a_concurrent_post_of_its_own_but_an_elected_mayor_is_not(tmp_path: Path):
    council = creyton_council(tmp_path)
    posts = {p.id: p for p in council.organization.posts}
    assert [(p.label, p.concurrent, p.selection) for p in posts.values()] == [
        ("Mayor", False, "elected"), ("Council Member, District 3", False, "elected"),
        ("Council Member, District 4", False, "elected"), ("Vice Mayor", True, "appointed")]
    names = {p.id: p.name for p in council.people}
    assert [(names[m.person_id], posts[m.post_id].label) for m in council.memberships if m.post_id] == [
        ("Ana Silva", "Mayor"), ("Bo Li", "Council Member, District 3"), ("Bo Li", "Vice Mayor")]


def test_creyton_leader_whose_term_is_titled_by_the_leadership_role_still_holds_a_council_post(tmp_path: Path):
    tabs = creyton.load(creyton_workbook(tmp_path / "factory.xlsx"))
    next(t for t in tabs["06_RoleTerm"] if t["role_term_id"] == "t-2")["title"] = "Vice Mayor"
    found = creyton.rosters(tabs, OCDID_BY_GEOID)
    council = next(r for r in found[PLACE] if r.organization.name == "X City Council")
    posts = {p.id: p for p in council.organization.posts}
    bo = next(p.id for p in council.people if p.name == "Bo Li")
    assert [(m.role, posts[m.post_id].role, posts[m.post_id].concurrent)
            for m in council.memberships if m.person_id == bo and m.post_id] == [
        ("Council Member", "Council Member", False), ("Vice Mayor", "Vice Mayor", True)]
    assert "Vice Mayor, District 3" in [r.label for r in flat(found)[PLACE]]


def test_creyton_leadership_title_goes_before_the_district_even_when_the_offices_title_names_it_too(tmp_path: Path):
    tabs = creyton.load(creyton_workbook(tmp_path / "factory.xlsx"))
    next(t for t in tabs["06_RoleTerm"] if t["role_term_id"] == "t-2")["title"] = "Council Member, District 3"
    assert "Council Member, District 3, Vice Mayor, District 3" in [
        r.label for r in flat(creyton.rosters(tabs, OCDID_BY_GEOID))[PLACE]]


def creyton_tabs(tmp_path: Path) -> creyton.Tabs:
    return creyton.load(creyton_workbook(tmp_path / "factory.xlsx"))


def row(tabs: creyton.Tabs, tab: str, column: str, value: str) -> dict[str, object]:
    return next(r for r in tabs[tab] if r[column] == value)


def test_creyton_sample_has_no_bad_rows(tmp_path: Path):
    assert creyton.bad_rows(creyton_tabs(tmp_path), OCDID_BY_GEOID) == {}


@pytest.mark.parametrize(("tab", "column", "value", "change", "why"), [
    ("06_RoleTerm", "role_term_id", "t-2", {"person_id": None}, "t-2: its person '' isn't in the workbook"),
    ("06_RoleTerm", "role_term_id", "t-2", {"office_id": "gone"}, "t-2: its office 'gone' isn't in the workbook"),
    ("06_RoleTerm", "role_term_id", "t-2", {"body_id": "gone"}, "t-2: its body 'gone' isn't in the workbook"),
    ("06_RoleTerm", "role_term_id", "t-2", {"title": " "}, "t-2: no title"),
    ("05_Person", "person_id", "p-bo", {"canonical_name": None}, "t-2: its person has no name"),
    ("04_Office", "office_id", "o-d3", {"office_name": None}, "t-2: its office has no name")])
def test_creyton_bad_row_is_left_out_by_name_and_the_rest_still_publish(
        tmp_path: Path, tab: str, column: str, value: str, change: dict[str, object], why: str):
    tabs = creyton_tabs(tmp_path)
    row(tabs, tab, column, value).update(change)
    assert why in creyton.bad_rows(tabs, OCDID_BY_GEOID)[PLACE]
    assert [r.name for r in flat(creyton.rosters(tabs, OCDID_BY_GEOID))[PLACE]] == ["Ana Silva", "Cy Ray"]
    assert creyton.bad_rows(tabs, {}) == {}


def test_creyton_names_a_leader_with_no_current_term_and_a_vacant_office_with_no_name(tmp_path: Path):
    tabs = creyton_tabs(tmp_path)
    tabs["06_RoleTerm"] = [t for t in tabs["06_RoleTerm"] if t["role_term_id"] != "t-2"]
    row(tabs, "04_Office", "office_id", "o-d4")["office_name"] = None
    assert creyton.bad_rows(tabs, OCDID_BY_GEOID) == {PLACE: ["o-d4: a vacant office with no name", "p-bo, Vice Mayor: no current term"]}
    assert "Council Member" not in str([p.label for r in creyton.rosters(tabs, OCDID_BY_GEOID)[PLACE] for p in r.organization.posts])


def test_creyton_division_outside_the_place_is_left_out_and_said(tmp_path: Path):
    tabs = creyton_tabs(tmp_path)
    county = "ocd-division/country:us/state:ca/county:x/council_district:3"
    row(tabs, "02_Division", "division_id", "d-3")["ocd_division_id"] = county
    council = next(r for r in creyton.rosters(tabs, OCDID_BY_GEOID)[PLACE] if r.organization.name == "X City Council")
    assert [p.division_id for p in council.organization.posts if p.label == "Council Member, District 3"] == [None]
    assert rosters.left_out(council) == [f"X City Council: posts.division_id {county!r}, not in this place"]


def test_creyton_vacant_office_is_a_post_no_one_holds(tmp_path: Path):
    council = creyton_council(tmp_path)
    vacant = next(p for p in council.organization.posts if p.label.endswith("District 4"))
    assert vacant.id not in {m.post_id for m in council.memberships}


def test_creyton_division_ids_take_the_places_own_spelling(tmp_path: Path):
    assert [p.division_id for p in creyton_council(tmp_path).organization.posts if p.division_id] == [
        DISTRICT, DISTRICT.replace(":3", ":4")]


def test_creyton_cites_every_source_of_a_term_with_its_publisher(tmp_path: Path):
    council = creyton_council(tmp_path)
    cited = [[(s.source_name, str(s.source_url)) for s in m.sourcing.sources_for("label")] for m in council.memberships]
    assert cited[0] == [("City of X", "https://x.gov/mayor"), ("City of X", "https://x.gov/council")]
    assert list(council.memberships[0].sourcing.sources) == ["creyton:s-mayor", "creyton:s-roster"]
    [roster_page] = council.memberships[1].sourcing.sources_for("label")
    assert roster_page.publication_date is None
    assert roster_page.retrieval_date is not None and [n.name for n in council.people[0].other_names] == [
        "Annie Silva", "A. Silva"]


# ---- jurisdictional: recorded responses, in the cache's layout --------------------------------------------------

def position(number: int, label: str, tenure: dict[str, object] | None) -> dict[str, object]:
    return {"id": number, "label": label, "body": {"id": 7, "name": "X City Council"}, "current_tenure": tenure}


RESPONSES = {
    "jid.json": {"data": [{"id": 42, "page_url": "https://jurisdictional.org/jurisdictions/42"}]},
    "bodies.json": {"data": [{"id": 7, "name": "X City Council", "legislative_type": "council"},
                             {"id": 8, "name": "X Planning Commission", "legislative_type": "commission"}]},
    "positions-7.json": {"data": [
        position(1, "Mayor", {"person": {"id": 5, "full_name": "Ana Silva"}, "start_date": "2022-12-01",
                              "source_url": "https://x.gov/council"}),
        position(2, "Council Member, District 3", {"person": {"id": 6, "full_name": "Bo Li",
                                                              "portrait": {"full": "https://x.gov/bo.jpg"}}}),
        position(3, "Council Member, District 4", None)]},
    # Person records, shaped like the recorded /api/v1/people/:id response (jurisdictional-cli's people/1.json).
    "people-5.json": {"data": {"id": 5, "full_name": "Ana Silva", "email": "ana@x.gov", "url": "https://x.gov/ana",
                               "wikipedia_url": "https://en.wikipedia.org/wiki/Ana_Silva",
                               "image": {"full": "https://jurisdictional.example/ana.webp"}}},
    "people-6.json": {"data": {"id": 6, "full_name": "Bo Li", "email": None, "url": None,
                               "image": {"full": "https://jurisdictional.example/bo.webp"}}},
}


def jurisdictional_cache(folder: Path) -> Path:
    (folder / GEOID).mkdir(parents=True)
    for name, body in RESPONSES.items():
        (folder / GEOID / name).write_text(json.dumps(body))
    return folder


def test_jurisdictional_positions_and_person_records_become_a_valid_feed_and_a_rerun_reads_nothing(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cache = jurisdictional_cache(tmp_path)

    def no_reads(*_: object, **__: object) -> object:
        raise AssertionError("a cached place was read from the API")

    monkeypatch.setattr(urllib.request, "urlopen", no_reads)
    jurisdictional.fetch(GEOID, cache)
    cached = jurisdictional.load(OCDID_BY_GEOID, cache)
    by_subject = flat(jurisdictional.rosters(cached))
    assert [(r.name, r.source_url, r.email, r.url, r.image) for r in by_subject[PLACE]] == [
        ("Ana Silva", "https://x.gov/council", "ana@x.gov", "https://x.gov/ana", "https://jurisdictional.example/ana.webp"),
        ("Bo Li", "https://jurisdictional.org/people/6", "", "", "https://x.gov/bo.jpg")]
    assert jurisdictional.place_pages(cached) == {PLACE: "https://jurisdictional.org/jurisdictions/42"}
    assert_publishes("jurisdictional", by_subject,
                     flat(jurisdictional.rosters(jurisdictional.load(OCDID_BY_GEOID, cache))))
