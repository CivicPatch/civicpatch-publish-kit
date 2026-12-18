"""The shell: read every publisher's feeds (publishers/publish.py writes them), compare each place, write
page/index.html, the one output that is committed (the feeds and their sources stay local). The comparison sees only what the feeds carry; the page's place links are read beside them.
"""

import sys
from pathlib import Path

import render
from compare import compare_place, statewide
from feed import folder, history
from model import Feeds, Publisher, Record
from places import ROOT, sample
from publishers import civicpatch, jurisdictional


def main(state: str) -> Path:
    """One state's comparison, every level's feed folder in it: a comparison is always one state."""
    places = sample(state)
    geoids = {p["geoid"] for p in places}
    publishers = sorted(folder.name for folder in (ROOT / "feeds" / state).glob("*/"))
    by_subject: dict[Publisher, dict[str, list[Record]]] = {
        p: history.records_by_subject([e for level in sorted((ROOT / "feeds" / state / p).glob("*/"))
                                     for e in folder.read(level)]) for p in publishers}
    feeds: dict[str, Feeds] = {p["geoid"]: {pub: by_subject[pub].get(p["ocdid"], []) for pub in publishers}
                               for p in places}
    across = statewide(feeds)
    _, place_rows = civicpatch.load()
    links = render.Links(websites=civicpatch.websites(place_rows, geoids),
                         jurisdictional_pages=jurisdictional.place_pages(jurisdictional.load(geoids)))
    static = ROOT / "static"
    credits = {p: found for p in publishers
               if (found := next(filter(None, map(folder.credited, sorted((ROOT / "feeds" / state / p).glob("*/")))),
                                 None))}
    html = render.page([compare_place(p, feeds[p["geoid"]], across) for p in places], across.fields, links,
                       credits, (static / "style.css").read_text(), (static / "page.js").read_text())
    out = ROOT / "page" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html)
    return out


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else "ca"))
