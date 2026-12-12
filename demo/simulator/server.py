"""A local playground: the working document at /, and the hosted publishers' feeds in data/ at /feeds, with a
Poll now button that reads them the way civicpatch's daily poll will.

State lives in memory, starting from the scrape's roster of Jane, Bob and Mia; restart to reset.
"""

import json
import sys
from collections.abc import Callable, Iterable
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from adapters import ADAPTERS_V1, day_of, empowered_v1
from engine import run, with_verified
from feeds import Listing, feed_name, feed_url_problem, file_url, lines, listed_files, safe_path, unread
from feeds_page import FeedState, Outcome, render_feeds
from model import RawUpdate, Received, fold, receive
from page import FRONTEND
from scenarios import BASE
from scenarios import POLICY as SCENARIO_POLICY
from working_document import render_document

DATA = Path(__file__).resolve().parents[2] / "data"
# Each folder in data/ is a hosted publisher, named by its folder: the simulator trusts them all, as the
# state repos' folder check (extension plan, step 10) would vouch for who wrote each one.
PUBLISHERS = sorted(p.name for p in DATA.iterdir() if (p / "datapackage.json").is_file()) if DATA.is_dir() else []
policy = with_verified(SCENARIO_POLICY, *PUBLISHERS)
adapters = {**ADAPTERS_V1, **{publisher: empowered_v1 for publisher in PUBLISHERS}}

received: list[Received] = list(run(BASE, policy, ADAPTERS_V1).received)
read_files: dict[str, frozenset[str]] = {}
last_poll: list[Outcome] | None = None
# Feeds added by URL on /feeds, e.g. the extension's feed behind Tailscale Funnel: publisher to its datapackage.json.
url_feeds: dict[str, str] = {}
url_listings: dict[str, Listing] = {}
message: str | None = None

MAX_BYTES = 5_000_000
TIMEOUT_SECONDS = 10


def fetch(url: str) -> str:
    """One GET, http(s) only, capped in size and time: the address came from a form."""
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("not an http or https address")
    request = Request(url, headers={"User-Agent": "civicpatch-simulator"})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError(f"over {MAX_BYTES} bytes")
    return body.decode("utf-8")


def trust(publishers: Iterable[str]) -> None:
    """The simulator trusts every feed it is given: the sample folders, and URLs the person adds themselves."""
    global policy, adapters
    policy = with_verified(policy, *publishers)
    adapters = {**adapters, **{publisher: empowered_v1 for publisher in publishers}}


def add_url_feed(url: str) -> str:
    """Checks the address by reading its datapackage.json now, and says what was added or why not."""
    url = url.strip()
    problem = feed_url_problem(url)
    if problem is not None:
        return f"Not added: {problem}."
    try:
        text = fetch(url)
    except (OSError, ValueError) as error:
        return f"Not added: couldn't read it ({error})."
    listing = listed_files(text)
    if listing.problem is not None:
        return f"Not added: {listing.problem}."
    publisher = feed_name(text, urlsplit(url).netloc)
    if publisher in PUBLISHERS or (publisher in url_feeds and url_feeds[publisher] != url):
        publisher = f"{publisher} ({urlsplit(url).netloc})"
    url_feeds[publisher] = url
    url_listings[publisher] = listing
    trust([publisher])
    return f"Added {publisher}: {len(listing.paths)} files listed."


def read_local(publisher: str) -> Callable[[str], str | None]:
    folder = DATA / publisher

    def read(path: str) -> str | None:
        target = folder / path
        return target.read_text() if safe_path(path) and target.is_file() else None

    return read


def read_remote(url: str) -> Callable[[str], str | None]:
    def read(path: str) -> str | None:
        where = file_url(url, path)
        if where is None:
            return None
        try:
            return fetch(where)
        except (OSError, ValueError):
            return None

    return read


def feed_states() -> list[FeedState]:
    states: list[FeedState] = []
    for publisher in PUBLISHERS:
        listing = listed_files((DATA / publisher / "datapackage.json").read_text())
        states.append(FeedState(publisher, f"data/{publisher}/", listing.paths, read_files.get(publisher, frozenset()), listing.problem))
    for publisher, url in url_feeds.items():
        listing = url_listings[publisher]
        states.append(FeedState(publisher, url, listing.paths, read_files.get(publisher, frozenset()), listing.problem))
    return states


def poll_feed(publisher: str, listing: Listing, read: Callable[[str], str | None]) -> list[Outcome]:
    """Reads one feed's unread files, in order, and receives each line as an update."""
    outcomes: list[Outcome] = []
    for path in unread(listing, read_files.get(publisher, frozenset())):
        text = read(path)
        if text is None:
            outcomes.append(Outcome(publisher, path, 0, "", "skipped", "not a file the feed can list, or it didn't load"))
            continue
        for line in lines(path, text):
            if line.event is None:
                outcomes.append(Outcome(publisher, path, line.number, "", "refused", line.problem or ""))
                continue
            id = str(line.event.get("id", ""))
            raw = RawUpdate(publisher, id, line.event, day_of(line.event.get("time", "0")))
            result = receive(raw, received, adapters, policy)
            received.append(result)
            outcomes.append(Outcome(publisher, path, line.number, id, result.status, result.reason))
        read_files[publisher] = read_files.get(publisher, frozenset()) | {path}
    return outcomes


def poll() -> list[Outcome]:
    """Reads every feed, the sample folders and then the URLs, as civicpatch's daily poll will."""
    outcomes: list[Outcome] = []
    for publisher in PUBLISHERS:
        listing = listed_files((DATA / publisher / "datapackage.json").read_text())
        outcomes += poll_feed(publisher, listing, read_local(publisher))
    for publisher, url in url_feeds.items():
        try:
            listing = listed_files(fetch(url))
        except (OSError, ValueError) as error:
            listing = Listing((), f"couldn't read datapackage.json ({error})")
        url_listings[publisher] = listing
        if listing.problem is not None:
            outcomes.append(Outcome(publisher, "datapackage.json", 0, "", "skipped", listing.problem))
            continue
        outcomes += poll_feed(publisher, listing, read_remote(url))
    return outcomes


STATIC_TYPES = {".css": "text/css", ".woff2": "font/woff2"}


def static_file(path: str) -> Path | None:
    folder, _, name = path.strip("/").partition("/")
    if folder not in ("css", "fonts") or "/" in name or name.startswith("."):
        return None
    candidate = FRONTEND / folder / name
    return candidate if candidate.suffix in STATIC_TYPES and candidate.is_file() else None


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, content_type: str, text: str) -> None:
        payload = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        if self.path == "/feeds":
            self._send(200, "text/html", render_feeds(feed_states(), last_poll, message))
            return
        if self.path == "/roster":
            roster = fold(received, policy)
            body = {"people": {o: {k: asdict(p) for k, p in m.items()} for o, m in roster.people.items()},
                    "reviews": list(roster.reviews),
                    "received": [f"{r.raw.publisher}/{r.raw.id}: {r.status} {r.reason}".strip() for r in received]}
            self._send(200, "application/json", json.dumps(body, indent=2))
            return
        found = static_file(self.path)
        if found is not None:
            payload = found.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", STATIC_TYPES[found.suffix])
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self._send(200, "text/html", render_document())

    def do_POST(self) -> None:
        global last_poll, message
        if self.path == "/poll":
            last_poll = poll()
            message = None
        elif self.path == "/feeds/add":
            length = int(self.headers.get("Content-Length") or 0)
            if length > 4096:
                self._send(413, "text/plain", "too large")
                return
            form = parse_qs(self.rfile.read(length).decode("utf-8", "replace"))
            message = add_url_feed((form.get("url") or [""])[0])
        else:
            self._send(404, "text/plain", "not found")
            return
        # A redirect, so reloading the page doesn't poll or add again.
        self.send_response(303)
        self.send_header("Location", "/feeds")
        self.send_header("Content-Length", "0")
        self.end_headers()

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    host = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
    print(f"http://{host}:{port}/", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
