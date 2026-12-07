from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from civicpatch_publisher.events import RosterKey, changed_rosters, organization_roster, people_changes, record_set
from civicpatch_publisher.feed import (
    FeedInfo,
    FeedWrite,
    compact,
    latest_rosters,
    next_feed,
    package_for,
    read_updates,
    run_file_name,
)
from civicpatch_publisher.models import Contributor, OrganizationRoster, PeopleChanges, Record

SOURCE = "https://demo.example"
SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
COUNCIL = "Seattle City Council"
KEY = RosterKey(SEATTLE, COUNCIL)
INFO = FeedInfo(name="demo-officials", title="Demo officials feed", description="Seattle, checked nightly.",
                homepage="https://demo.example",
                contributors=(Contributor(title="Data team", email="data@demo.example", organization="Demo"),))

JANE = Record(name="Jane Doe", label="Council Member, District 1", source_url="https://seattle.gov/doe")
BOB = Record(name="Bob Ray", label="Council Member, District 2", source_url="https://seattle.gov/ray")


def _at(month: int, day: int) -> datetime:
    return datetime(2026, month, day, 17, tzinfo=UTC)


def _roster(time: datetime, *records: Record) -> OrganizationRoster:
    return organization_roster(SOURCE, SEATTLE, COUNCIL, records, time)


def _run(written: list[FeedWrite], current: list[OrganizationRoster], time: datetime) -> list[FeedWrite]:
    """One publisher run: read the feed, keep what changed, write it."""
    files = {w.file_name: w.file_text for w in written}
    package = written[-1].package if written else None
    paths = package.resources[0].path if package else ()
    sent = [update for path in paths for update in read_updates(files[path])]
    write = next_feed(INFO, package, changed_rosters(latest_rosters(sent), current), time)
    return written if write is None else [*written, write]


def _feed_rosters(written: list[FeedWrite]) -> dict[RosterKey, frozenset[str]]:
    files = {w.file_name: w.file_text for w in written}
    paths = written[-1].package.resources[0].path
    latest = latest_rosters(update for path in paths for update in read_updates(files[path]))
    return {key: record_set(data.records) for key, data in latest.items()}


def test_a_run_with_no_updates_writes_nothing():
    assert next_feed(INFO, None, [], _at(12, 6)) is None


def test_the_first_run_writes_a_file_and_a_package_listing_it():
    write = next_feed(INFO, None, [_roster(_at(12, 6), JANE, BOB)], _at(12, 6))
    assert write is not None
    assert write.package.resources[0].path == (write.file_name,)
    assert write.file_name.startswith("2026-12-06T170000Z-")
    assert read_updates(write.file_text) == (_roster(_at(12, 6), JANE, BOB),)


def test_runs_add_files_at_the_end_and_skip_unchanged_rosters():
    written = _run([], [_roster(_at(12, 1), JANE, BOB)], _at(12, 1))
    written = _run(written, [_roster(_at(12, 2), BOB, JANE)], _at(12, 2))
    assert len(written) == 1
    written = _run(written, [_roster(_at(12, 3), JANE)], _at(12, 3))
    assert [w.file_name for w in written] == list(written[-1].package.resources[0].path)
    assert _feed_rosters(written) == {KEY: record_set([JANE])}


def test_two_runs_in_the_same_second_get_different_names():
    assert run_file_name(_at(12, 6), "one\n") != run_file_name(_at(12, 6), "two\n")


def test_a_name_already_listed_is_refused():
    first = next_feed(INFO, None, [_roster(_at(12, 6), JANE)], _at(12, 6))
    assert first is not None
    with pytest.raises(ValueError, match="already in the feed"):
        next_feed(INFO, first.package, [_roster(_at(12, 6), JANE)], _at(12, 6))


def test_people_changes_are_written_but_are_not_a_roster():
    change = people_changes(SOURCE, SEATTLE, [JANE.model_copy(update={"organization_label": COUNCIL})], _at(12, 6))
    write = next_feed(INFO, None, [change], _at(12, 6))
    assert write is not None
    assert isinstance(read_updates(write.file_text)[0], PeopleChanges)
    assert latest_rosters(read_updates(write.file_text)) == {}


def test_a_bad_line_is_refused_when_read():
    with pytest.raises(ValidationError):
        read_updates('{"specversion": "1.0"}\n')


def test_compaction_joins_a_finished_month_and_reads_back_the_same_rosters():
    written = _run([], [_roster(_at(11, 2), JANE, BOB)], _at(11, 2))
    written = _run(written, [_roster(_at(11, 20), JANE)], _at(11, 20))
    written = _run(written, [_roster(_at(12, 3), JANE, BOB)], _at(12, 3))
    files = {w.file_name: w.file_text for w in written}
    joined = compact(INFO, written[-1].package, files, "2026-11", _at(12, 6))
    assert joined is not None
    december = written[-1].file_name
    assert joined.package.resources[0].path == ("2026-11.jsonl", december)
    assert _feed_rosters([*written, joined]) == _feed_rosters(written)


def test_compaction_refuses_a_month_that_isnt_over():
    written = _run([], [_roster(_at(12, 2), JANE)], _at(12, 2))
    with pytest.raises(ValueError, match="isn't over"):
        compact(INFO, written[-1].package, {}, "2026-12", _at(12, 6))


def test_compaction_leaves_files_the_publisher_named_alone():
    run = next_feed(INFO, None, [_roster(_at(11, 2), JANE)], _at(11, 2))
    assert run is not None
    listed = ("my-november.jsonl", run.file_name)
    files = {"my-november.jsonl": "", run.file_name: run.file_text}
    joined = compact(INFO, package_for(INFO, listed), files, "2026-11", _at(12, 6))
    assert joined is not None
    assert joined.package.resources[0].path == ("my-november.jsonl", "2026-11.jsonl")
