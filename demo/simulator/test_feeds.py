import json
from pathlib import Path

from feeds import Listing, lines, listed_files, safe_path, unread

DATA = Path(__file__).resolve().parents[2] / "data"


def package(path: object) -> str:
    return json.dumps({"name": "creyton", "resources": [{"name": "readme", "path": "README.md"},
                                                        {"name": "updates", "format": "jsonl", "path": path}]})


def test_listed_files_reads_a_list_or_one_file() -> None:
    assert listed_files(package(["a.jsonl", "b.jsonl"])) == Listing(("a.jsonl", "b.jsonl"))
    assert listed_files(package("a.jsonl")) == Listing(("a.jsonl",))


def test_listed_files_says_what_is_wrong() -> None:
    assert listed_files("{").problem is not None
    assert listed_files("[]").problem == "datapackage.json isn't a JSON object"
    assert listed_files(json.dumps({"resources": []})).problem == 'datapackage.json has no resource named "updates"'
    assert listed_files(package([1])).problem == 'the "updates" resource lists no files'


def test_a_second_poll_reads_only_files_added_since() -> None:
    first = listed_files(package(["a.jsonl"]))
    assert unread(first, frozenset()) == ("a.jsonl",)
    assert unread(first, frozenset({"a.jsonl"})) == ()
    assert unread(listed_files(package(["a.jsonl", "b.jsonl"])), frozenset({"a.jsonl"})) == ("b.jsonl",)


def test_listed_files_stay_in_the_folder() -> None:
    assert safe_path("2026-12-01-roster.jsonl") and safe_path("2026/12.jsonl")
    for path in ("../other/x.jsonl", "/etc/passwd", "a//b", "./a", ""):
        assert not safe_path(path), path


def test_a_bad_line_is_reported_and_the_rest_still_count() -> None:
    found = lines("a.jsonl", '{"id": "1"}\n\nnot json\n[1]\n{"id": "2"}\n')
    assert [(line.number, line.event, line.problem is None) for line in found] == [
        (1, {"id": "1"}, True), (3, None, False), (4, None, False), (5, {"id": "2"}, True)]


def test_the_sample_feeds_are_readable() -> None:
    for folder in ("civicpatch", "creyton"):
        listing = listed_files((DATA / folder / "datapackage.json").read_text())
        assert listing.problem is None and listing.paths, folder
        for path in listing.paths:
            assert safe_path(path)
            assert all(line.problem is None for line in lines(path, (DATA / folder / path).read_text())), path


def test_poll_now_reads_each_feed_once_and_creyton_removes_bob() -> None:
    import server

    first = server.poll()
    assert {o.status for o in first} == {"accepted"} and len(first) == 4
    assert server.poll() == []
    roster = server.fold(server.received, server.POLICY)
    assert sorted(p.name for p in roster.people["council"].values()) == ["Jane Doe", "Mia Lee"]
