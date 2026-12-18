import json
from pathlib import Path

from jsonschema import Draft202012Validator

from feed import files, folder, history, package, update_v1
from model import Record

SCHEMA = json.loads((Path(__file__).parents[3] / "schema" / "update.v1.json").read_text())
TIME, LATER = "2026-12-11T00:00:00Z", "2026-12-12T00:00:00Z"
SOURCE = "https://creyton.example"
SUBJECT = "ocd-jurisdiction/country:us/state:ca/place:x/government"
SUBJECTS = {"1": SUBJECT}
ABOUT = package.About("Creyton", "https://creyton.example", "Cy", "cy@creyton.example", "Creyton", "ODbL-1.0",
                      "https://opendatacommons.org/licenses/odbl/1-0/")


def mayor(**fields: str) -> Record:
    values = {"name": "Ana Silva", "label": "Mayor", "organization_name": "City Council",
              "source_url": "https://x.gov/council", **fields}
    return Record(**values)


def build(*records: Record, time: str = TIME) -> list[update_v1.Json]:
    return update_v1.build("creyton", SOURCE, {"1": list(records)}, SUBJECTS, time).events


def test_events_validate_against_update_v1_with_partial_dates():
    built = update_v1.build("civicpatch", SOURCE, {"1": [mayor(start_date="2022", end_date="2028-11")]}, SUBJECTS, TIME)
    assert built.left_out == []
    assert update_v1.schema_problems(Draft202012Validator(SCHEMA), built.events[0]) == []


def test_the_schema_still_refuses_a_date_that_is_not_one():
    assert update_v1.schema_problems(Draft202012Validator(SCHEMA), build(mayor(end_date="soon"))[0])


def test_one_roster_per_organization():
    clerk = mayor(name="Cal Clerk", label="City Clerk", organization_name="City Officers")
    assert [history.key(e)[1] for e in build(mayor(), clerk)] == ["City Council", "City Officers"]


def test_a_record_without_organization_or_source_is_left_out_and_said():
    built = update_v1.build("creyton", SOURCE, {"1": [mayor(organization_name=""), mayor(name="Bo Chen", source_url="")]},
                       SUBJECTS, TIME)
    assert built.events == []
    assert built.left_out == ["1 Ana Silva: no organization_name", "1 Bo Chen: no source_url"]


def test_records_come_back_as_they_went_in():
    record = mayor(email="ana@x.gov", start_date="2022-12-01")
    assert history.records_by_subject(files.events_in(files.jsonl(build(record)))) == {SUBJECT: [record]}


def test_a_rerun_of_the_same_roster_is_the_same_bytes():
    assert files.jsonl(build(mayor())) == files.jsonl(build(mayor()))


def test_a_later_roster_replaces_the_earlier_one():
    events = build(mayor()) + build(mayor(name="Bo Chen"), time=LATER)
    assert [r.name for r in history.records_by_subject(events)[SUBJECT]] == ["Bo Chen"]


def test_an_unchanged_roster_is_not_sent_again_even_in_another_order():
    sent = build(mayor(), mayor(name="Bo Chen", label="Council Member"))
    again = build(mayor(name="Bo Chen", label="Council Member"), mayor(), time=LATER)
    assert history.changes("creyton", SOURCE, sent, again, LATER) == []


def test_a_changed_roster_is_sent():
    sent = build(mayor())
    assert history.changes("creyton", SOURCE, sent, build(mayor(email="ana@x.gov"), time=LATER), LATER) != []


def test_an_organization_that_is_gone_gets_an_empty_roster():
    clerk = mayor(name="Cal Clerk", label="City Clerk", organization_name="City Officers")
    sent = build(mayor(), clerk)
    new = history.changes("creyton", SOURCE, sent, build(mayor(), time=LATER), LATER)
    assert [(history.key(e)[1], len(history.rosters([e])[history.key(e)])) for e in new] == [("City Officers", 0)]
    assert update_v1.schema_problems(Draft202012Validator(SCHEMA), new[0]) == []
    assert [r.name for r in history.records_by_subject(sent + new)[SUBJECT]] == ["Ana Silva"]


def test_files_split_by_size_in_order():
    events = build(mayor()) + build(mayor(name="Bo Chen"), time=LATER)
    one = len(files.jsonl(events[:1]).encode())
    assert [len(c) for c in files.chunks(events, max_bytes=one)] == [1, 1]
    assert [len(c) for c in files.chunks(events)] == [2]


def test_about_needs_every_field_an_https_homepage_and_an_email():
    assert package.about_problems(ABOUT) == []
    bad = package.About("Creyton", "http://creyton.example", "", "not-an-email", "Creyton", "", "http://x.example")
    assert package.about_problems(bad) == ["contact_name is empty", "license_name is empty",
                                           "homepage must start with https://", "contact_email is not an email address",
                                           "license_url must start with https://"]


def test_datapackage_lists_files_contributors_and_license_as_data_package_v2():
    made = package.datapackage("creyton", ABOUT, ["2026-12-11-abc.jsonl"])
    assert package.listed(json.dumps(made)) == ["2026-12-11-abc.jsonl"]
    assert made["contributors"] == [{"title": "Cy", "email": "cy@creyton.example", "organization": "Creyton"}]
    assert made["$schema"] == "https://datapackage.org/profiles/2.0/datapackage.json"
    assert made["licenses"] == [{"name": "ODbL-1.0", "path": "https://opendatacommons.org/licenses/odbl/1-0/"}]


def test_a_feed_folder_only_ever_grows(tmp_path: Path):
    first = build(mayor())
    folder.append(tmp_path, "creyton", ABOUT, first, TIME)
    listed_once = package.listed((tmp_path / "datapackage.json").read_text())
    unchanged = history.changes("creyton", SOURCE, folder.read(tmp_path), build(mayor(), time=LATER), LATER)
    folder.append(tmp_path, "creyton", ABOUT, unchanged, LATER)
    assert package.listed((tmp_path / "datapackage.json").read_text()) == listed_once
    changed = history.changes("creyton", SOURCE, folder.read(tmp_path), build(mayor(name="Bo Chen"), time=LATER),
                           LATER)
    folder.append(tmp_path, "creyton", ABOUT, changed, LATER)
    names = package.listed((tmp_path / "datapackage.json").read_text())
    assert names[:1] == listed_once and len(names) == 2
    assert (tmp_path / listed_once[0]).read_text() == files.jsonl(first)


def test_credit_reads_title_homepage_and_license_back():
    made = json.dumps(package.datapackage("creyton", ABOUT, []))
    assert package.credit(made) == package.Credit("Creyton", "https://creyton.example", "ODbL-1.0",
                                                  "https://opendatacommons.org/licenses/odbl/1-0/")
