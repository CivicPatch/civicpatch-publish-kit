"""The sample's places (sample.tsv), by state, and the project folder every path starts from. A comparison is
always one state's places."""

import csv
import re
from pathlib import Path

from model import Level, Place

ROOT = Path(__file__).parent
FEEDS = ROOT / "feeds"
PROBLEMS = "problems.json"  # Contract: publishers/publish.py writes it in feeds/<state>/, build.py shows it


def state_of(ocdid: str) -> str:
    """ "ca" from an OCD id (…/state:ca/…), or "" when it names none."""
    found = re.search(r"/state:([a-z]{2})(?:/|$)", ocdid)
    return found.group(1) if found else ""


def level_of(ocdid: str) -> Level:
    """ "state" for a state's own government, "county" for a county's, "local" for everything below."""
    tail = ocdid.split("/state:", 1)[-1].split("/")[1:] if "/state:" in ocdid else []
    places = [part for part in tail if part != "government"]
    if not places:
        return "state"
    return "county" if len(places) == 1 and places[0].startswith("county:") else "local"


def sample(state: str = "") -> list[Place]:
    """The sample's places; only one state's when `state` is given."""
    with (ROOT / "sample.tsv").open() as f:
        places = [Place(geoid=r["geoid"], ocdid=r["ocdid"], name=r["name"]) for r in csv.DictReader(f, delimiter="\t")]
    return [p for p in places if not state or state_of(p["ocdid"]) == state]


def states() -> list[str]:
    return sorted({state_of(p["ocdid"]) for p in sample()} - {""})
