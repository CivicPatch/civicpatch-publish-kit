import json
import shutil
import sys
from pathlib import Path

import render
import schema_table
from compare import Files, compare_place, statewide
from feed import file
from model import Field, Place, PlaceComparison, Problem, Publisher, Unfetched
from places import FEEDS, PROBLEMS, ROOT, sample
from publishers import about, civicpatch, jurisdictional
from publishers.rosters import Ocdid, Problems, Roster, left_out

ByPlace = dict[Ocdid, list[Roster]]


def read(folder: Path) -> ByPlace:
    out: ByPlace = {}
    for path in sorted(folder.glob("*.jsonl")):
        for roster in file.read(path):
            out.setdefault(str(roster.organization.jurisdiction_id), []).append(roster)
    return out


def problems(saved: dict[Publisher, Problems], by_publisher: dict[Publisher, ByPlace], places: list[Place]) -> list[Problem]:
    return [Problem(place["name"], publisher, line) for place in places for publisher, by_place in by_publisher.items()
            for line in (*saved.get(publisher, {}).get(place["ocdid"], []),
                         *(line for roster in by_place.get(place["ocdid"], []) for line in left_out(roster)))]


def overview(rosters: list[Roster], comparisons: list[PlaceComparison], publisher: Publisher,
             unfetched: Unfetched | None) -> render.Overview:
    extra: dict[Field, int] = {}
    for found in (c.extra[publisher] for c in comparisons):
        extra = {field: extra.get(field, 0) + n for field, n in found.items()}
    return render.Overview(schema_table.filled(rosters), schema_table.collected(rosters), unfetched, extra,
                           sum(c.extra_people[publisher] for c in comparisons))


def copy_files(feeds: Path, page: Path) -> dict[Publisher, list[str]]:
    data = page / "data"
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True)
    found: dict[Publisher, list[str]] = {}
    for path in sorted(feeds.glob("*/*.jsonl")):
        copied = shutil.copyfile(path, data / f"{feeds.name}-{path.parent.name}-{path.name}")
        found.setdefault(path.parent.name, []).append(f"data/{copied.name}")
    return found


def main(state: str, feeds: Path = FEEDS, with_files: bool = False) -> Path:
    places = sample(state)
    ocdid_by_geoid = {p["geoid"]: p["ocdid"] for p in places}
    by_publisher = {folder.name: read(folder) for folder in sorted((feeds / state).glob("*/"))}
    files: dict[Ocdid, Files] = {o: {pub: found.get(o, []) for pub, found in by_publisher.items()}
                                 for o in ocdid_by_geoid.values()}
    cached = jurisdictional.load(ocdid_by_geoid)
    unfetched = {"jurisdictional": jurisdictional.unfetched(cached)}
    across = statewide(files, unfetched)
    comparisons = [compare_place(p, files[p["ocdid"]], across) for p in places]
    _, place_rows = civicpatch.load()
    links = render.Links(website_by_ocdid=civicpatch.websites(place_rows, set(ocdid_by_geoid.values())),
                         jurisdictional_page_by_ocdid=jurisdictional.place_pages(cached))
    shown = {pub: [r for o in files for r in files[o][pub]] for pub in by_publisher}
    overviews = {pub: overview(rosters, comparisons, pub, unfetched.get(pub)) for pub, rosters in shown.items()}
    saved = feeds / state / PROBLEMS
    found = problems(json.loads(saved.read_text()), by_publisher, places) if saved.exists() else None
    credited = {pub: whose for pub, whose in about.read().items() if pub in by_publisher}
    static = ROOT / "static"
    out = ROOT / "page" / "index.html"
    out.parent.mkdir(exist_ok=True)
    downloads = copy_files(feeds / state, out.parent) if with_files else {}
    html = render.page(comparisons, overviews, links, credited, found, (static / "style.css").read_text(),
                       (static / "page.js").read_text(), downloads)
    out.write_text(html)
    return out


if __name__ == "__main__":
    states = [arg for arg in sys.argv[1:] if arg != "--files"]
    print(main(states[0] if states else "ca", with_files="--files" in sys.argv))
