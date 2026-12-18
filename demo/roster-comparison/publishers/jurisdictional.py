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
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from civic_schemas.membership import Membership
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.image import Image

from places import ROOT, sample
from publishers.rosters import (
    Problems,
    Roster,
    RostersByJurisdiction,
    as_written,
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
        positions = data(_get(f"{API}/bodies/{body['id']}/positions", folder / f"positions-{body['id']}.json"))
        for person in holders(positions):
            _get(f"{API}/people/{person}", folder / f"people-{person}.json")


def read(path: Path) -> list[Json]:
    return data(json.loads(path.read_text())) if path.exists() else []


def load(ocdid_by_geoid: dict[str, str], cache: Path = CACHE) -> dict[str, Cached]:
    out: dict[str, Cached] = {}
    for geoid, ocdid in ocdid_by_geoid.items():
        folder = cache / geoid
        if not (folder / "jid.json").exists():
            continue
        out[ocdid] = Cached(place=read(folder / "jid.json"), bodies=read(folder / "bodies.json"),
                            positions=[p for path in sorted(folder.glob("positions-*.json")) for p in read(path)],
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


def membership(position: Json, organization: Organization) -> Membership:
    tenure, label, source = tenure_of(position), text(position.get("label")), source_url(position)
    start_date, url = text(tenure.get("start_date")), web_url(source)
    return Membership(
        person_id=person_id("jurisdictional", text(holder_of(position).get("id"))),
        organization_id=organization.id,
        post_id=post_id(organization, label),
        label=label,
        valid_from=full_date(start_date),
        accurate_asof=full_date(text(tenure.get("verified_on"))),
        identifiers=own_ids("tenure", tenure),
        sourcing=sourcing("jurisdictional", "label", pages(url)),
        reviews=refused("sourcing", source, url),
        metadata=as_written(start_date=start_date, end_date=text(tenure.get("end_date"))))


def roster(ocdid: str, positions: list[Json], cached: Cached) -> Roster:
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
    return Roster(organization, tuple(person(h, cached.people.get(i, {})) for i, h in holders.items()),
                  tuple(membership(p, organization) for p in held))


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
    # Constraint: an empty response reads as one row with no id ({"data": [], "count": 0}).
    return [p for p in cached.positions if text(p.get("id"))]


def bad_rows(cache: dict[str, Cached]) -> Problems:
    found = {ocdid: [f"position {text(p.get('id'))}: {why}" for p in listed(cached) if (why := position_problem(p))]
             for ocdid, cached in cache.items()}
    return {ocdid: lines for ocdid, lines in found.items() if lines}


def rosters(cache: dict[str, Cached]) -> RostersByJurisdiction:
    out: RostersByJurisdiction = {}
    for ocdid, cached in cache.items():
        by_body: dict[str, list[Json]] = {}
        for position in listed(cached):
            if not position_problem(position):
                by_body.setdefault(text(obj(position.get("body")).get("id")), []).append(position)
        found = [roster(ocdid, mine, cached) for mine in by_body.values() if any(map(tenure_of, mine))]
        if found:
            out[ocdid] = found
    return out


def place_pages(cache: dict[str, Cached]) -> dict[str, str]:
    """Each place's page on jurisdictional.org."""
    return {ocdid: text(c.place[0].get("page_url")) for ocdid, c in cache.items() if c.place}


if __name__ == "__main__":
    try:
        for place in sample():
            fetch(place["geoid"])
    except OutOfReads as e:
        sys.exit(f"stopped: {e} reads left")
