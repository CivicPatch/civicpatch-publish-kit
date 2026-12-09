"""A local playground: the working document at /, and the hosted publishers' feeds in data/ at /feeds, with a
Poll now button that reads them the way civicpatch's daily poll will.

State lives in memory, starting from the scrape's roster of Jane, Bob and Mia; restart to reset.
"""

import json
import sys
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from adapters import ADAPTERS_V1, day_of, empowered_v1
from engine import run, with_verified
from feeds import lines, listed_files, safe_path, unread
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
POLICY = with_verified(SCENARIO_POLICY, *PUBLISHERS)
ADAPTERS = {**ADAPTERS_V1, **{publisher: empowered_v1 for publisher in PUBLISHERS}}

received: list[Received] = list(run(BASE, POLICY, ADAPTERS_V1).received)
read_files: dict[str, frozenset[str]] = {}
last_poll: list[Outcome] | None = None


def feed_states() -> list[FeedState]:
    states: list[FeedState] = []
    for publisher in PUBLISHERS:
        listing = listed_files((DATA / publisher / "datapackage.json").read_text())
        states.append(FeedState(publisher, listing.paths, read_files.get(publisher, frozenset()), listing.problem))
    return states


def poll() -> list[Outcome]:
    """Reads every feed's unread files, in order, and receives each line as an update."""
    outcomes: list[Outcome] = []
    for publisher in PUBLISHERS:
        folder = DATA / publisher
        listing = listed_files((folder / "datapackage.json").read_text())
        for path in unread(listing, read_files.get(publisher, frozenset())):
            target = folder / path
            if not safe_path(path) or not target.is_file():
                outcomes.append(Outcome(publisher, path, 0, "", "skipped", "not a file in the publisher's folder"))
                continue
            for line in lines(path, target.read_text()):
                if line.event is None:
                    outcomes.append(Outcome(publisher, path, line.number, "", "refused", line.problem or ""))
                    continue
                id = str(line.event.get("id", ""))
                raw = RawUpdate(publisher, id, line.event, day_of(line.event.get("time", "0")))
                result = receive(raw, received, ADAPTERS, POLICY)
                received.append(result)
                outcomes.append(Outcome(publisher, path, line.number, id, result.status, result.reason))
            read_files[publisher] = read_files.get(publisher, frozenset()) | {path}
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
            self._send(200, "text/html", render_feeds(feed_states(), last_poll))
            return
        if self.path == "/roster":
            roster = fold(received, POLICY)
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
        global last_poll
        if self.path != "/poll":
            self._send(404, "text/plain", "not found")
            return
        # The form sends no body worth reading; answer with a redirect, so reloading the page doesn't poll again.
        last_poll = poll()
        self.send_response(303)
        self.send_header("Location", "/feeds")
        self.send_header("Content-Length", "0")
        self.end_headers()

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    host = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
    print(f"http://{host}:{port}/", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
