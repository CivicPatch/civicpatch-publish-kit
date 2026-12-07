"""A local playground: the scenario report at /, and a fake /api/v1/updates to send your own updates to.

The `X-Publisher` header stands in for the API key. State lives in memory, starting from the scrape's
roster of Jane, Bob and Mia; restart to reset.
"""

import json
import sys
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from adapters import ADAPTERS_V1, DEMO, SECONDS_PER_DAY
from engine import Send, run, with_verified
from model import RawUpdate, Received, fold, receive
from page import FRONTEND
from working_document import render_document
from scenarios import BASE
from scenarios import POLICY as SCENARIO_POLICY

POLICY = with_verified(SCENARIO_POLICY, DEMO)

received: list[Received] = list(run(BASE, POLICY, ADAPTERS_V1).received)


def parse_events(body: str) -> list[dict[str, object]]:
    text = body.strip()
    if text.startswith("["):
        return list(json.loads(text))
    if "\n" in text:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return [json.loads(text)]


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
        self._cors()
        self.end_headers()
        self.wfile.write(payload)

    def _cors(self) -> None:
        # Any page may send here, so the published working document can target a local server.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Publisher")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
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
        if self.path != "/api/v1/updates":
            self._send(404, "text/plain", "not found")
            return
        publisher = self.headers.get("X-Publisher", "")
        body = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode()
        try:
            events = parse_events(body)
        except json.JSONDecodeError as error:
            self._send(400, "text/plain", f"not JSON: {error}")
            return
        outcomes = []
        for event in events:
            today = int(time.time() // SECONDS_PER_DAY)
            item = Send(RawUpdate(publisher, str(event.get("id", "")), event, today)).raw
            result = receive(item, received, ADAPTERS_V1, POLICY)
            received.append(result)
            outcomes.append({"id": item.id, "status": result.status, "reason": result.reason})
        self._send(202, "application/json", json.dumps(outcomes, indent=2))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    host = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
    print(f"http://{host}:{port}/", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
