"""jurisdictional.org: `fetch` caches the API's council seats per place and each holder's person record, `load`
reads that cache, and `rosters` and `place_pages` map it (pure). Positions give the roster (who holds which seat);
a person record adds what positions lack (`email`, `url`), at one read per person.

Only council bodies are read: commissions are appointed and out of scope
(plan: 2026-12-11-roster-comparison.md, Decisions).
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from http.client import HTTPException
from pathlib import Path
from typing import cast

from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.shared.dates import fuzzy_precedes
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.image import Image

from model import Unfetched
from places import ROOT, sample
from publishers.membership import Membership
from publishers.rosters import (
    BadRow,
    Dates,
    Roster,
    RostersByJurisdiction,
    date_text,
    dates,
    email_detail,
    full_date,
    identifiers,
    links,
    one_per_label,
    pages,
    person_id,
    phone_detail,
    post_id,
    refused,
    sourcing,
    web_url,
)

API = "https://jurisdictional.org/api/v1"
SITE = "https://jurisdictional.org"
PER_PAGE = 500
NO_OCD_ID = frozenset({"0649582"})  # Constraint: Mountain House has a council but no OCD id in their list
MIN_LEFT = 10  # stop fetching with this many free reads still in hand
CACHE = ROOT / "inputs" / "jurisdictional"
STOP_ON = (401, 403, 429)  # Constraint: a refused key or a spent limit fails every later read too
TOKEN = "JURISDICTIONAL_TOKEN"  # the environment variable holding an API key; sent as a Bearer token, never saved

Json = dict[str, object]


@dataclass(frozen=True)
class Cached:
    """What the cache holds for one place."""
    place: list[Json]
    bodies: list[Json] = field(default_factory=list[Json])
    positions: list[Json] = field(default_factory=list[Json])
    people: dict[str, Json] = field(default_factory=dict[str, Json])  # person id -> its record
    whole: bool = True


class OutOfReads(Exception):
    pass


def data(doc: object) -> list[Json]:
    """The rows of a response, whether it's {"data": [...]}, {"data": {...}} or a bare list."""
    wrapped = obj(doc)
    body: object = wrapped.get("data", wrapped) if wrapped else doc
    items: list[object] = list(cast(list[object], body)) if isinstance(body, list) else [body]
    return [d for d in map(obj, items) if d]


def obj(value: object) -> Json:
    return cast(Json, value) if isinstance(value, dict) else {}


def text(value: object) -> str:
    return "" if value is None else str(value).strip()


def is_city(row: Json) -> bool:
    geoid = text(row.get("geoid"))
    return geoid.isdigit() and bool(row.get("ocd_id") or row.get("governed_by_id") or geoid in NO_OCD_ID)


def governing_id(place: Json) -> str:
    return text(place.get("governed_by_id")) or text(place.get("id"))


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
    part = path.with_suffix(".part")
    part.write_bytes(body)
    part.replace(path)
    print(f"  read {url}  ({left} left)", file=sys.stderr)
    if left < MIN_LEFT:
        raise OutOfReads(left)
    time.sleep(0.5)
    return json.loads(body)


def holders(positions: list[Json]) -> list[str]:
    """The ids of the people holding the seats."""
    return [i for p in positions if (i := text(obj(obj(p.get("current_tenure")).get("person")).get("id")))]


def fetch_seats(geoid: str, cache: Path = CACHE) -> list[str]:
    folder = cache / geoid
    place = data(_get(f"{API}/jurisdictions?jid=place:{geoid}", folder / "jid.json"))
    if not place:
        return []
    bodies = data(_get(f"{API}/jurisdictions/{governing_id(place[0])}/bodies", folder / "bodies.json"))
    return [person for body in councils(bodies) for person in holders(
        data(_get(f"{API}/bodies/{body['id']}/positions", folder / f"positions-{body['id']}.json")))]


def fetch_person(geoid: str, person: str, cache: Path = CACHE) -> None:
    _get(f"{API}/people/{person}", cache / geoid / f"people-{person}.json")


def fetch(geoid: str, cache: Path = CACHE) -> None:
    for person in fetch_seats(geoid, cache):
        fetch_person(geoid, person, cache)


def fetch_places(state: str, cache: Path = CACHE) -> list[str]:
    rows: list[Json] = []
    page = 1
    while True:
        found = data(_get(f"{API}/jurisdictions?state={state.upper()}&level=place&per_page={PER_PAGE}&page={page}",
                          cache / f"places-{state}-{page}.json"))
        rows += found
        if len(found) < PER_PAGE:
            break
        page += 1
    cities = {text(row.get("geoid")): row for row in rows if is_city(row)}
    for geoid, row in cities.items():
        path = cache / geoid / "jid.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"data": [row]}))
    return list(cities)


def attempt[T](what: str, read_it: Callable[[], T], failed: list[str]) -> T | None:
    try:
        return read_it()
    except urllib.error.HTTPError as e:
        if e.code in STOP_ON:
            raise
        failed.append(f"{what}: HTTP {e.code}")
        return None


def fetch_state(state: str, cache: Path = CACHE) -> list[str]:
    failed: list[str] = []
    people = [(geoid, person) for geoid in fetch_places(state, cache)
              for person in attempt(geoid, partial(fetch_seats, geoid, cache), failed) or []]
    for geoid, person in people:
        attempt(f"{geoid} person {person}", partial(fetch_person, geoid, person, cache), failed)
    return failed


def read(path: Path) -> list[Json]:
    return data(json.loads(path.read_text())) if path.exists() else []


def _whole(folder: Path, bodies: list[Json]) -> bool:
    return (folder / "bodies.json").exists() and all(
        (folder / f"positions-{body['id']}.json").exists() for body in councils(bodies))


def load(ocdid_by_geoid: dict[str, str], cache: Path = CACHE) -> dict[str, Cached]:
    out: dict[str, Cached] = {}
    for geoid, ocdid in ocdid_by_geoid.items():
        folder = cache / geoid
        if not (folder / "jid.json").exists():
            continue
        out[ocdid] = Cached(place=read(folder / "jid.json"), bodies=read(folder / "bodies.json"),
                            positions=[p for path in sorted(folder.glob("positions-*.json")) for p in read(path)],
                            whole=_whole(folder, read(folder / "bodies.json")),
                            people={text(p.get("id")): p for path in folder.glob("people-*.json") for p in read(path)})
    return out


# ---- pure ------------------------------------------------------------------------------------

def tenure_of(position: Json) -> Json:
    return obj(position.get("current_tenure"))


def holder_of(position: Json) -> Json:
    return obj(tenure_of(position).get("person"))


def source_url(position: Json) -> str:
    # Constraint: the response never gives the person's page, /people/<id>.
    holder = text(holder_of(position).get("id"))
    return text(tenure_of(position).get("source_url")) or (f"{SITE}/people/{holder}" if holder else "")


def own_ids(id_type: str, item: Json) -> Identifiers:
    return Identifiers([*identifiers("jurisdictional", id_type, text(item.get("id"))),
                        *identifiers("jurisdictional", "ocd_id", text(item.get("ocd_id")))])


def portrait(holder: Json) -> Image | None:
    found = obj(holder.get("portrait"))
    url, license = web_url(text(found.get("full"))), text(found.get("license"))
    if not url:
        return None
    # Constraint: civic_schemas has one word for the public domain; theirs says whose ("public-domain-ca-gov").
    return Image(url=url, license="public-domain" if license.startswith("public-domain") else license or None,
                 credit=text(found.get("attribution")) or None)


def person(holder: Json, detail: Json) -> Person:
    # Constraint: `url` is the person's official page; `wikipedia_url` is not one.
    source_id, email, url = text(holder.get("id")), text(detail.get("email")), text(detail.get("url"))
    image = (text(obj(holder.get("portrait")).get("full")) or text(holder.get("image_url"))
             or text(obj(detail.get("image")).get("full")) or text(detail.get("image_url")))
    email_kept, link_url, image_url = email_detail(email), web_url(url), web_url(image)
    return Person(
        id=person_id("jurisdictional", source_id),
        name=text(holder.get("full_name")),
        given_name=text(holder.get("first_name")) or None,
        family_name=text(holder.get("last_name")) or None,
        contact_details=[email_kept] if email_kept else [],
        links=links(link_url),
        image=portrait(holder) or (Image(url=image_url) if image_url else None),
        identifiers=own_ids("person", holder),
        reviews=refused("contact_details", email, email_kept) + refused("links", url, link_url)
        + refused("image", image, image_url))


def post(position: Json) -> Post:
    return Post(label=text(position.get("label")), identifiers=own_ids("position", position))


def tenure_dates(tenure: Json, today: str) -> Dates:
    # Constraint: their end_date is "the recorded departure, else the scheduled term end", with no word on which.
    start, end = text(tenure.get("start_date")), text(tenure.get("end_date"))
    when = date_text(end)
    return dates(start, left=end) if when and fuzzy_precedes(when, today) else dates(start, term_end=end)


def membership(position: Json, organization: Organization, today: str) -> Membership:
    tenure, label, source = tenure_of(position), text(position.get("label")), source_url(position)
    when, url = tenure_dates(tenure, today), web_url(source)
    return Membership(
        person_id=person_id("jurisdictional", text(holder_of(position).get("id"))),
        organization_id=organization.id,
        post_id=post_id(organization, label),
        label=label,
        valid_from=when.start,
        valid_to=when.left,
        partial_term_end_date=when.term_end,
        accurate_asof=full_date(text(tenure.get("verified_on"))),
        identifiers=own_ids("tenure", tenure),
        sourcing=sourcing("jurisdictional", "label", pages(url)),
        reviews=when.reviews + refused("sourcing", source, url))


def roster(ocdid: str, positions: list[Json], cached: Cached, today: str) -> Roster:
    held, named_body = list(filter(tenure_of, positions)), obj(positions[0].get("body"))
    body = next((b for b in cached.bodies if b.get("id") == named_body.get("id")), Json())
    website, phone = text(body.get("website_url")), phone_detail(text(body.get("phone")))
    url = web_url(website)
    organization = Organization(
        jurisdiction_id=ocdid,
        name=text(named_body.get("name")),
        url=url,
        contact_details=[phone] if phone else [],
        posts=one_per_label(map(post, positions)),
        identifiers=own_ids("body", named_body),
        reviews=refused("url", website, url))
    holders = {text(h.get("id")): h for h in map(holder_of, held)}
    return Roster(organization=organization,
                  people=tuple(person(h, cached.people.get(i, {})) for i, h in holders.items()),
                  memberships=tuple(membership(p, organization, today) for p in held))


def position_problem(position: Json) -> str:
    body, holder = obj(position.get("body")), holder_of(position)
    if not (text(body.get("id")) and text(body.get("name"))):
        return "its body has no id or name"
    if not text(position.get("label")):
        return "no label"
    if tenure_of(position) and not (text(holder.get("id")) and text(holder.get("full_name"))):
        return "its holder has no id or name"
    return ""


def listed(cached: Cached) -> list[Json]:
    return [p for p in cached.positions if text(p.get("id"))]


def bad_rows(cache: dict[str, Cached]) -> list[BadRow]:
    def bad(ocdid: str, position: Json, why: str) -> BadRow:
        body = obj(position.get("body"))
        return BadRow(ocdid, f"position {text(position.get('id'))}: {why}", text(body.get("id")), text(body.get("name")))

    return [bad(ocdid, p, why) for ocdid, cached in cache.items() for p in listed(cached) if (why := position_problem(p))]


def answered(cache: dict[str, Cached]) -> frozenset[str]:
    return frozenset(ocdid for ocdid, cached in cache.items() if cached.place and cached.whole)


def rosters(cache: dict[str, Cached], today: str) -> RostersByJurisdiction:
    out: RostersByJurisdiction = {}
    for ocdid, cached in cache.items():
        by_body: dict[str, list[Json]] = {}
        for position in listed(cached):
            if not position_problem(position):
                by_body.setdefault(text(obj(position.get("body")).get("id")), []).append(position)
        found = [roster(ocdid, mine, cached, today) for mine in by_body.values() if any(map(tenure_of, mine))]
        if found:
            out[ocdid] = found
    return out


def unfetched(cache: dict[str, Cached]) -> Unfetched:
    """Contract: who we never asked for what only a person's own record has: not the same as their having none."""
    return Unfetched(frozenset({"Person.contact_details: email", "Person.links", "Person.image"}), frozenset(
        person_id("jurisdictional", holder) for cached in cache.values() for holder in holders(cached.positions)
        if holder not in cached.people))


def place_pages(cache: dict[str, Cached]) -> dict[str, str]:
    """Each place's page on jurisdictional.org."""
    return {ocdid: text(c.place[0].get("page_url")) for ocdid, c in cache.items() if c.place}


def main(args: list[str]) -> str:
    failed: list[str] = []
    try:
        if args:
            failed = fetch_state(args[0].lower())
        else:
            for place in sample():
                attempt(place["geoid"], partial(fetch, place["geoid"]), failed)
    except OutOfReads as e:
        return f"stopped: {e} reads left; run it again once the limit resets"
    except (OSError, HTTPException) as e:
        return f"stopped: {e}; run it again to continue"
    return "\n".join(["failed; run it again to retry:", *failed]) if failed else ""


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or None)
