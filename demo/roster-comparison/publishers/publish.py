import json
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from feed import file, history
from model import LEVELS, Publisher
from places import FEEDS, PROBLEMS, ROOT, level_of, sample, state_of, states
from publishers import about, civicpatch, creyton, jurisdictional
from publishers.about import About
from publishers.rosters import Ocdid, Problems, Reading, problems

QUESTIONS = {"title": "Title", "homepage": "Publisher's website (https://…)",
             "license_name": "Data license, as the source states it (ODbL-1.0, CC-BY-4.0, CC0-1.0, …)",
             "license_url": "License URL (https://…)"}


def ask(publisher: Publisher, found: About) -> About:
    """Asks for what is missing or wrong, until nothing is; Enter keeps the value shown in brackets."""
    while wrong := about.problems(found):
        print(f"\n{publisher}: {'; '.join(wrong)}")
        for name, question in QUESTIONS.items():
            current = getattr(found, name)
            answer = input(f"  {question}{f' [{current}]' if current else ''}: ").strip()
            found = replace(found, **{name: answer or current})
    return found


def complete_about() -> None:
    found = about.read()
    lacking = [f"{p}: {'; '.join(wrong)}" for p, a in found.items() if (wrong := about.problems(a))]
    if not lacking:
        return
    if not sys.stdin.isatty():
        sys.exit(f"{about.ABOUT.name} is incomplete; run `mise run feeds` in a terminal to fill it in:\n  " +
                 "\n  ".join(lacking))
    about.save({p: ask(p, a) for p, a in found.items()})
    print(f"saved to {about.ABOUT.relative_to(ROOT)}")


def sources(workbook: Path, ocdid_by_geoid: dict[str, str]) -> dict[Publisher, Reading]:
    memberships, places = civicpatch.load()
    ocdids, today = set(ocdid_by_geoid.values()), datetime.now(UTC).date().isoformat()
    tabs, cached = creyton.load(workbook), jurisdictional.load(ocdid_by_geoid)
    return {"creyton": Reading(creyton.rosters(tabs, ocdid_by_geoid), creyton.bad_rows(tabs, ocdid_by_geoid),
                               creyton.answered(tabs, ocdid_by_geoid)),
            "civicpatch": Reading(civicpatch.rosters(memberships, ocdids), civicpatch.bad_rows(memberships, ocdids),
                                  civicpatch.answered(places, ocdids)),
            "jurisdictional": Reading(jurisdictional.rosters(cached, today), jurisdictional.bad_rows(cached),
                                      jurisdictional.answered(cached))}


def within(reading: Reading, places: set[Ocdid]) -> Reading:
    return Reading({o: found for o, found in reading.rosters.items() if o in places},
                   [row for row in reading.bad_rows if row.ocdid in places], reading.answered & places)


def publish(path: Path, reading: Reading) -> str:
    before = file.read(path)
    after = history.updated(before, reading)
    if after == before:
        return f"{len(after)} organizations, nothing changed"
    file.replace(path, after)
    who = history.changes(before, after)
    return f"{len(after)} organizations, {len(who.joined)} joined, {len(who.left)} left, {len(who.changed)} changed"


def main(workbook: Path, feeds: Path = FEEDS) -> None:
    complete_about()
    readings = sources(workbook, {p["geoid"]: p["ocdid"] for p in sample()})
    for state in states():
        left_out: dict[Publisher, Problems] = {}
        for publisher, reading in readings.items():
            for level in LEVELS:
                if places := {p["ocdid"] for p in sample(state) if level_of(p["ocdid"]) == level}:
                    done = publish(feeds / state / publisher / f"{level}.jsonl", within(reading, places))
                    print(f"{state}/{publisher}/{level}: {done}")
            left_out[publisher] = problems(row for row in reading.bad_rows if state_of(row.ocdid) == state)
        (feeds / state / PROBLEMS).write_text(json.dumps(left_out, indent=2) + "\n")
        for publisher, by_jurisdiction in left_out.items():
            for ocdid, found in by_jurisdiction.items():
                print(*(f"{publisher} {ocdid}: left out {line}" for line in found), sep="\n")


if __name__ == "__main__":
    workbook = Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else None
    if workbook is None or not workbook.is_file():
        sys.exit("set CREYTON_WORKBOOK to the Creyton workbook (.xlsx), e.g.\n"
                 '  export CREYTON_WORKBOOK=~/plans/civicpatch/civicpatch-publish-kit/"CA Jurisdiction Factory v0.1.xlsx"')
    main(workbook)
