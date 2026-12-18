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
from publishers import civicpatch, creyton, jurisdictional

VALIDATOR = Draft202012Validator(json.loads((Path(__file__).parents[3] / "schema" / "update.v1.json").read_text()))
GEOID = "0600001"
SUBJECTS = {GEOID: "ocd-jurisdiction/country:us/state:ca/place:x/government"}
TIME, LATER = "2026-12-11T00:00:00Z", "2026-12-12T00:00:00Z"


def feed_of(publisher: Publisher, by_geoid: dict[str, list[Record]], time: str) -> list[update_v1.Json]:
    events = update_v1.build(publisher, f"https://{publisher}.example", by_geoid, SUBJECTS, time).events
    assert events and [p for e in events for p in update_v1.schema_problems(VALIDATOR, e)] == []
    return events


def without_time_and_id(events: list[update_v1.Json]) -> str:
    return files.jsonl({k: v for k, v in e.items() if k not in ("time", "id")} for e in events)


def assert_publishes(publisher: Publisher, by_geoid: dict[str, list[Record]], again: dict[str, list[Record]]):
    first, second = feed_of(publisher, by_geoid, TIME), feed_of(publisher, again, LATER)
    assert without_time_and_id(first) == without_time_and_id(second)
    assert files.jsonl(first) == files.jsonl(feed_of(publisher, again, TIME))


# ---- civicpatch: a folder of Parquet tables shaped like cdn.civicpatch.org/parquet ----------------------------

CIVICPATCH_TABLES = {
    "jurisdictions": f"""SELECT '{SUBJECTS[GEOID]}' AS jurisdiction_ocdid, 'X' AS name, 'ca' AS state,
                                '{{"geoid": "{GEOID}", "url": "https://x.gov"}}' AS data""",
    "organizations": "SELECT 1 AS id, 'X City Council' AS name",
    "roles": "SELECT * FROM (VALUES (1, 'Mayor', 1), (2, 'Council Member', 2)) t(id, label, priority)",
    "posts": f"""SELECT * FROM (VALUES (1, 1, NULL), (2, 2, '{SUBJECTS[GEOID]}/council_district:3'))
                 t(id, role_id, division_ocdid)""",
    "people": """SELECT * FROM (VALUES
                   (1, 'Ana Silva', ['https://x.gov/ana'], ['ana@x.gov'], ['555-0100'], [], NULL, ['Ana M. Silva']),
                   (2, 'Bo Li', ['https://x.gov/bo'], [], [], [], 'https://x.gov/bo.jpg', []))
                 t(id, name, source_urls, emails, phones, urls, image, other_names)""",
    "memberships": f"""SELECT * FROM (VALUES
                   ('{SUBJECTS[GEOID]}', 1, 1, 1, DATE '2022-12-01', NULL, '', NULL),
                   ('{SUBJECTS[GEOID]}', 1, 2, 2, DATE '2024-12-01', DATE '2028-12-01', '', NULL),
                   ('{SUBJECTS[GEOID]}', 1, 2, 1, DATE '2020-12-01', DATE '2022-12-01', '', TIMESTAMP '2022-12-01'))
                 t(jurisdiction_ocdid, organization_id, person_id, post_id, start_date, end_date, label, closed_at)""",
}


def civicpatch_parquet(folder: Path) -> str:
    con = duckdb.connect()
    for table, select in CIVICPATCH_TABLES.items():
        (folder / table).mkdir()
        con.execute(f"COPY ({select}) TO '{folder / table / 'data.parquet'}' (FORMAT parquet)")
    return str(folder)


def test_civicpatch_parquet_becomes_a_valid_feed_and_reruns_the_same(tmp_path: Path):
    seats, places = civicpatch.load(civicpatch_parquet(tmp_path))
    by_geoid = civicpatch.records(seats, {GEOID})
    assert sorted((r.name, r.label, r.email, r.start_date) for r in by_geoid[GEOID]) == [
        ("Ana Silva", "Mayor", "ana@x.gov", "2022-12-01"), ("Bo Li", "Council Member, District 3", "", "2024-12-01")]
    assert civicpatch.websites(places, {GEOID}) == {GEOID: "https://x.gov"}
    assert_publishes("civicpatch", by_geoid, civicpatch.records(civicpatch.load(str(tmp_path))[0], {GEOID}))


# ---- Creyton: a workbook with the tabs and columns the module reads -------------------------------------------

CREYTON_TABS: dict[str, list[list[object]]] = {
    "01_Jurisdiction": [["jurisdiction_id", "geoid", "name", "municipal_type"], ["j-x", GEOID, "X", "City"]],
    "02_Division": [["division_id", "division_type", "name", "ocd_division_id"],
                    ["d-3", "council_district", "X District 3", f"{SUBJECTS[GEOID]}/council_district:3"]],
    "03_Body": [["body_id", "name"], ["b-council", "X City Council"]],
    "04_Office": [["office_id", "represented_division_id"], ["o-mayor", None], ["o-d3", "d-3"], ["o-clerk", None]],
    "05_Person": [["person_id", "canonical_name", "email", "phone", "image_url", "source_ids"],
                  ["p-ana", "Ana Silva", "ana@x.gov", None, None, "s-roster"],
                  ["p-bo", "Bo Li", None, "555-0101", "https://x.gov/bo.jpg", "s-roster"],
                  ["p-cy", "Cy Ray", None, None, None, "s-roster"]],
    "06_RoleTerm": [["jurisdiction_id", "status", "person_id", "office_id", "title", "body_id", "source_ids",
                     "valid_from", "valid_to"],
                    ["j-x", "CURRENT", "p-ana", "o-mayor", "Mayor", "b-council", "s-mayor", "2022-12-01", None],
                    ["j-x", "CURRENT", "p-bo", "o-d3", "Council Member", "b-council", None, "2024", "2028-12"],
                    ["j-x", "CURRENT", "p-cy", "o-clerk", "City Clerk", None, None, None, None],
                    ["j-x", "FORMER", "p-bo", "o-mayor", "Mayor", "b-council", None, "2018", "2022"]],
    "07_LeadershipRole": [["person_id", "role_title", "status"], ["p-bo", "Vice Mayor", "CURRENT"]],
    "08_SourceEvidence": [["source_id", "url"], ["s-roster", "https://x.gov/council"],
                          ["s-mayor", "https://x.gov/mayor"]],
}


def creyton_workbook(path: Path) -> Path:
    book = openpyxl.Workbook()
    book.remove(book.active) if book.active else None
    for name, rows in CREYTON_TABS.items():
        sheet = book.create_sheet(name)
        for row in [*rows, [None] * len(rows[0])]:  # a blank row at the end, as the real tabs have
            sheet.append(row)
    book.save(path)
    return path


def test_creyton_workbook_becomes_a_valid_feed_and_reruns_the_same(tmp_path: Path):
    workbook = creyton_workbook(tmp_path / "factory.xlsx")
    by_geoid = creyton.records(creyton.load(workbook), {GEOID})
    assert [(r.name, r.label, r.organization_name, r.source_url) for r in by_geoid[GEOID]] == [
        ("Ana Silva", "Mayor", "X City Council", "https://x.gov/mayor"),
        ("Bo Li", "Council Member, Vice Mayor, District 3", "X City Council", "https://x.gov/council"),
        ("Cy Ray", "City Clerk", "City of X", "https://x.gov/council")]
    assert_publishes("creyton", by_geoid, creyton.records(creyton.load(workbook), {GEOID}))


# ---- jurisdictional: recorded responses, in the cache's layout --------------------------------------------------

def position(seat: int, label: str, tenure: dict[str, object] | None) -> dict[str, object]:
    return {"id": seat, "label": label, "body": {"id": 7, "name": "X City Council"}, "current_tenure": tenure}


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


def test_jurisdictional_seats_and_person_records_become_a_valid_feed_and_a_rerun_reads_nothing(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cache = jurisdictional_cache(tmp_path)

    def no_reads(*_: object, **__: object) -> object:
        raise AssertionError("a cached place was read from the API")

    monkeypatch.setattr(urllib.request, "urlopen", no_reads)
    jurisdictional.fetch(GEOID, cache)
    cached = jurisdictional.load({GEOID}, cache)
    by_geoid = jurisdictional.records(cached)
    assert [(r.name, r.source_url, r.email, r.url, r.image) for r in by_geoid[GEOID]] == [
        ("Ana Silva", "https://x.gov/council", "ana@x.gov", "https://x.gov/ana", "https://jurisdictional.example/ana.webp"),
        ("Bo Li", "https://jurisdictional.org/people/6", "", "", "https://x.gov/bo.jpg")]  # the seat's portrait first
    assert jurisdictional.place_pages(cached) == {GEOID: "https://jurisdictional.org/jurisdictions/42"}
    assert_publishes("jurisdictional", by_geoid, jurisdictional.records(jurisdictional.load({GEOID}, cache)))
