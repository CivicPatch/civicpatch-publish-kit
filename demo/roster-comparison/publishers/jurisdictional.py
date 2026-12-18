"""jurisdictional.org: `fetch` caches the API's council seats per place and each holder's person record, `load`
reads that cache, and `records` and `place_pages` map it (pure). Positions give the roster (who holds which seat);
a person record adds what positions lack (`email`, `url`), at one read per person.

Only council bodies are read: commissions are appointed and out of scope
(plan: 2026-12-11-roster-comparison.md, Decisions).
"""

import json
import os
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from model import Record
from places import ROOT, sample

API = "https://jurisdictional.org/api/v1"
SITE = "https://jurisdictional.org"
MIN_LEFT = 10  # stop fetching with this many free reads still in hand
CACHE = ROOT / "inputs" / "jurisdictional"
TOKEN = "JURISDICTIONAL_TOKEN"  # the environment variable holding an API key; sent as a Bearer token, never saved

Json = dict[str, object]


@dataclass(frozen=True)
class Cached:
    """What the cache holds for one place."""
    place: list[Json]
    bodies: list[Json] = field(default_factory=list[Json])
    positions: list[Json] = field(default_factory=list[Json])
    people: dict[str, Json] = field(default_factory=dict[str, Json])  # person id -> its record


class OutOfReads(Exception):
    pass


def data(doc: object) -> list[Json]:
    """The rows of a response, whether it's {"data": [...]}, {"data": {...}} or a bare list."""
    wrapped = obj(doc)
    body: object = wrapped.get("data") or wrapped if wrapped else doc
    items: list[object] = list(cast(list[object], body)) if isinstance(body, list) else [body]
    return [d for d in map(obj, items) if d]


def obj(value: object) -> Json:
    return cast(Json, value) if isinstance(value, dict) else {}


def text(value: object) -> str:
    return "" if value is None else str(value).strip()


def councils(bodies: list[Json]) -> list[Json]:
    return [b for b in bodies if b.get("legislative_type") == "council"]


# ---- shell -----------------------------------------------------------------------------------

def _get(url: str, path: Path) -> object:
    """The cached response, or the API's, saved; raises OutOfReads when the reads run low."""
    if path.exists():
        return json.loads(path.read_text())
    token = os.environ.get(TOKEN, "")
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"} if token else {})
    with urllib.request.urlopen(request, timeout=30) as resp:
        left = int(resp.headers.get("x-ratelimit-remaining", "0"))
        body = resp.read()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    print(f"  read {url}  ({left} left)", file=sys.stderr)
    if left < MIN_LEFT:
        raise OutOfReads(left)
    time.sleep(0.5)
    return json.loads(body)


def holders(positions: list[Json]) -> list[str]:
    """The ids of the people holding the seats."""
    return [i for p in positions if (i := text(obj(obj(p.get("current_tenure")).get("person")).get("id")))]


def fetch(geoid: str, cache: Path = CACHE) -> None:
    """About 3 reads for a new place (its id, its bodies, its council's seats), then one per seat holder; none once
    cached."""
    folder = cache / geoid
    place = data(_get(f"{API}/jurisdictions?jid=place:{geoid}", folder / "jid.json"))
    if not place:
        return
    bodies = data(_get(f"{API}/jurisdictions/{place[0]['id']}/bodies", folder / "bodies.json"))
    for body in councils(bodies):
        seats = data(_get(f"{API}/bodies/{body['id']}/positions", folder / f"positions-{body['id']}.json"))
        for person in holders(seats):
            _get(f"{API}/people/{person}", folder / f"people-{person}.json")


def read(path: Path) -> list[Json]:
    return data(json.loads(path.read_text())) if path.exists() else []


def load(geoids: set[str], cache: Path = CACHE) -> dict[str, Cached]:
    out: dict[str, Cached] = {}
    for geoid in geoids:
        folder = cache / geoid
        if not (folder / "jid.json").exists():
            continue
        out[geoid] = Cached(place=read(folder / "jid.json"), bodies=read(folder / "bodies.json"),
                            positions=[p for path in sorted(folder.glob("positions-*.json")) for p in read(path)],
                            people={text(p.get("id")): p for path in folder.glob("people-*.json") for p in read(path)})
    return out


# ---- pure ------------------------------------------------------------------------------------

def record(position: Json, people: dict[str, Json]) -> Record | None:
    """A seat's current holder, or None for an open seat. The seat gives the roster; the holder's person record, when
    cached, adds `email` and `url` (their official page; `wikipedia_url` is not one) and a portrait the seat lacks.
    The source is their own when they cite one; else the person's page on jurisdictional.org (/people/<id>: not in
    the response, checked by hand on 2026-12-11)."""
    tenure = obj(position.get("current_tenure"))
    if not tenure:
        return None
    person, body = obj(tenure.get("person")), obj(position.get("body"))
    detail = people.get(text(person.get("id")), {})
    person_page = f"{SITE}/people/{text(person.get('id'))}" if text(person.get("id")) else ""
    image = (text(obj(person.get("portrait")).get("full")) or text(person.get("image_url"))
             or text(obj(detail.get("image")).get("full")) or text(detail.get("image_url")))
    return Record(name=text(person.get("full_name")), label=text(position.get("label")),
                  organization_name=text(body.get("name")),
                  source_url=text(tenure.get("source_url")) or person_page,
                  email=text(detail.get("email")), url=text(detail.get("url")), image=image,
                  start_date=text(tenure.get("start_date")), end_date=text(tenure.get("end_date")))


def records(cache: dict[str, Cached]) -> dict[str, list[Record]]:
    out: dict[str, list[Record]] = {}
    for geoid, cached in cache.items():
        held = [r for p in cached.positions if (r := record(p, cached.people)) is not None]
        if held:
            out[geoid] = held
    return out


def place_pages(cache: dict[str, Cached]) -> dict[str, str]:
    """Each place's page on jurisdictional.org."""
    return {geoid: text(c.place[0].get("page_url")) for geoid, c in cache.items() if c.place}


if __name__ == "__main__":
    try:
        for place in sample():
            fetch(place["geoid"])
    except OutOfReads as e:
        sys.exit(f"stopped: {e} reads left")
