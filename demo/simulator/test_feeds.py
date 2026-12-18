import json
from pathlib import Path

from feeds import Listing, feed_name, feed_url_problem, file_url, lines, listed_files, safe_path, unread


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


def test_a_feed_address_must_be_a_web_datapackage() -> None:
    assert feed_url_problem("https://box.tail1234.ts.net/civicpatch-feed-demo/datapackage.json") is None
    assert feed_url_problem("file:///etc/datapackage.json") == "use an http or https address"
    assert feed_url_problem("https://box.example/feed/") == "use the address of the feed's datapackage.json"


def test_listed_files_are_found_next_to_the_datapackage() -> None:
    base = "https://box.example/feed/datapackage.json"
    assert file_url(base, "2026-12-12-a.jsonl") == "https://box.example/feed/2026-12-12-a.jsonl"
    assert file_url(base, "2026/12.jsonl") == "https://box.example/feed/2026/12.jsonl"
    assert file_url(base, "../other.jsonl") is None
    assert file_url(base, "/etc/passwd") is None


def test_a_feed_is_named_by_its_datapackage() -> None:
    assert feed_name(json.dumps({"name": "civicpatch-feed-demo"}), "box.example") == "civicpatch-feed-demo"
    assert feed_name("{", "box.example") == "box.example"
    assert feed_name(json.dumps({"name": " "}), "box.example") == "box.example"


SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
MEMBERS = "https://www.seattle.gov/council/members"
JANE = {"name": "Jane Doe", "label": "Council Member, District 1", "source_url": MEMBERS}
BOB = {"name": "Bob Ray", "label": "Council Member, District 2", "source_url": MEMBERS}
MIA = {"name": "Mia Lee", "label": "Mayor", "source_url": MEMBERS}


def roster(id: str, day: str, *records: dict[str, str]) -> str:
    return json.dumps({"specversion": "1.0", "id": id, "source": "https://example.org",
                       "type": "org.civicpatch.organization_roster", "subject": SEATTLE, "time": f"{day}T12:00:00Z",
                       "dataschema": "https://civicpatch.org/schemas/updates/v1.json",
                       "data": {"organization_name": "Seattle City Council", "records": list(records)}}) + "\n"


def test_a_feed_added_by_url_is_polled_once_and_a_later_roster_removes_bob(tmp_path: Path) -> None:
    import functools
    import threading
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    import server

    feed = tmp_path / "my-feed"
    feed.mkdir()
    (feed / "a.jsonl").write_text(roster("a", "2026-11-15", JANE, BOB, MIA))
    (feed / "b.jsonl").write_text(roster("b", "2026-12-01", JANE, MIA))
    (feed / "datapackage.json").write_text(json.dumps(
        {"name": "my-feed", "resources": [{"name": "updates", "format": "jsonl", "path": ["a.jsonl", "b.jsonl"]}]}))

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(tmp_path)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{httpd.server_address[1]}/my-feed/datapackage.json"
        assert server.add_url_feed(url) == "Added my-feed: 2 files listed."
        assert server.add_url_feed("https://x.example/feed/") == "Not added: use the address of the feed's datapackage.json."
        outcomes = [o for o in server.poll() if o.publisher == "my-feed"]
        assert [(o.file, o.status) for o in outcomes] == [("a.jsonl", "accepted"), ("b.jsonl", "accepted")]
        assert [o for o in server.poll() if o.publisher == "my-feed"] == []
        roster_now = server.fold(server.received, server.policy)
        assert sorted(p.name for p in roster_now.people["council"].values()) == ["Jane Doe", "Mia Lee"]
    finally:
        httpd.shutdown()
