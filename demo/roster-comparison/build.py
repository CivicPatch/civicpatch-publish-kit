"""The shell: read every publisher's feeds (publishers/publish.py writes them), compare each place, write
page/index.html, the one output that is committed (the feeds and their sources stay local). The comparison sees only what the feeds carry; the page's place links are read beside them.
"""

import json
import sys
from pathlib import Path

import render
from compare import compare_place, statewide
from feed import folder, history
from model import Feeds, Place, Problem, Publisher, Record
from places import PROBLEMS, ROOT, sample
from publishers import civicpatch, jurisdictional


def problems(saved: dict[Publisher, dict[str, list[str]]], places: list[Place]) -> list[Problem]:
    return [Problem(place["name"], publisher, line) for place in places for publisher, by_jurisdiction in saved.items()
            for line in by_jurisdiction.get(place["ocdid"], [])]


def main(state: str) -> Path:
    """One state's comparison, every level's feed folder in it: a comparison is always one state."""
    places = sample(state)
    ocdid_by_geoid = {p["geoid"]: p["ocdid"] for p in places}
    publishers = sorted(folder.name for folder in (ROOT / "feeds" / state).glob("*/"))
    by_subject: dict[Publisher, dict[str, list[Record]]] = {
        p: history.records_by_subject([e for level in sorted((ROOT / "feeds" / state / p).glob("*/"))
                                     for e in folder.read(level)]) for p in publishers}
    feeds: dict[str, Feeds] = {p["ocdid"]: {pub: by_subject[pub].get(p["ocdid"], []) for pub in publishers}
                               for p in places}
    across = statewide(feeds)
    _, place_rows = civicpatch.load()
    links = render.Links(website_by_ocdid=civicpatch.websites(place_rows, set(ocdid_by_geoid.values())),
                         jurisdictional_page_by_ocdid=jurisdictional.place_pages(jurisdictional.load(ocdid_by_geoid)))
    static = ROOT / "static"
    credits = {p: found for p in publishers
               if (found := next(filter(None, map(folder.credited, sorted((ROOT / "feeds" / state / p).glob("*/")))),
                                 None))}
    saved = ROOT / "feeds" / state / PROBLEMS
    left_out = problems(json.loads(saved.read_text()), places) if saved.exists() else None
    html = render.page([compare_place(p, feeds[p["ocdid"]], across) for p in places], across.fields, links,
                       credits, left_out, (static / "style.css").read_text(), (static / "page.js").read_text())
    out = ROOT / "page" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html)
    return out


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else "ca"))
