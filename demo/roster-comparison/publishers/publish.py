"""The publishers' shell: read each one's source, and add what changed to its update.v1 feed folder,
`feeds/<state>/<publisher>/<level>/`.

Usage: python -m publishers.publish <creyton workbook .xlsx>. Each feed's title, homepage and contact come from
`feeds.toml` (local, not committed); whatever it lacks is asked for here, once, and saved. Every event is checked
against schema/update.v1.json before anything is written; a roster that didn't change isn't sent again.
"""

import json
import sys
import tomllib
from dataclasses import asdict, fields, replace
from datetime import UTC, datetime
from pathlib import Path

from jsonschema import Draft202012Validator

from feed import folder, history, package, update_v1
from model import LEVELS, Level, Publisher, Record
from places import PROBLEMS, ROOT, level_of, sample, states
from publishers import civicpatch, creyton, jurisdictional, rosters

SCHEMA = ROOT.parent.parent / "schema" / "update.v1.json"
FEEDS = ROOT / "feeds"
ABOUT = ROOT / "feeds.toml"
# The publishers this demo builds feeds for: the comparison knows them only by their feed folders.
PUBLISHERS: tuple[Publisher, ...] = ("creyton", "civicpatch", "jurisdictional")
# What each question offers before you answer: homepages, and a license only where the source states one
# (jurisdictional.org/license, read 2026-12-12; civicpatch's open data and Creyton's workbook state none).
DEFAULTS: dict[Publisher, package.About] = {
    "creyton": package.About("Creyton CA Jurisdiction Factory", "", "", "", "", "", ""),
    "civicpatch": package.About("civicpatch open data", "https://civicpatch.org", "", "", "civicpatch", "", ""),
    "jurisdictional": package.About("jurisdictional.org", "https://jurisdictional.org", "", "", "Jurisdictional",
                                    "ODbL-1.0", "https://opendatacommons.org/licenses/odbl/1-0/"),
}
QUESTIONS = {"title": "Feed title", "homepage": "Publisher's website (https://…)", "contact_name": "Contact name",
             "contact_email": "Contact email (public: it is in the feed)", "organization": "Contact's organization",
             "license_name": "Data license, as the source states it (e.g. ODbL-1.0)",
             "license_url": "License URL (https://…)"}


def read_about() -> dict[Publisher, package.About]:
    saved = tomllib.loads(ABOUT.read_text()) if ABOUT.exists() else {}
    out: dict[Publisher, package.About] = {}
    for publisher in PUBLISHERS:
        table = saved.get(publisher, {})
        given = {f.name: str(table.get(f.name, "")) for f in fields(package.About)}
        out[publisher] = package.About(**{k: v or getattr(DEFAULTS[publisher], k) for k, v in given.items()})
    return out


def save_about(about: dict[Publisher, package.About]) -> None:
    # json.dumps of a str is a valid TOML basic string.
    ABOUT.write_text("".join(f"[{p}]\n" + "".join(f"{k} = {json.dumps(v)}\n" for k, v in asdict(a).items()) + "\n"
                             for p, a in about.items()))


def ask(publisher: Publisher, about: package.About) -> package.About:
    """Asks for what is missing or wrong, until nothing is; Enter keeps the value shown in brackets."""
    while problems := package.about_problems(about):
        print(f"\n{publisher}'s feed: {'; '.join(problems)}")
        for name, question in QUESTIONS.items():
            current = getattr(about, name)
            answer = input(f"  {question}{f' [{current}]' if current else ''}: ").strip()
            about = replace(about, **{name: answer or current})
    return about


def complete_about() -> dict[Publisher, package.About]:
    about = read_about()
    if all(not package.about_problems(a) for a in about.values()):
        return about
    if not sys.stdin.isatty():
        lacking = [f"{p}: {'; '.join(package.about_problems(a))}" for p, a in about.items() if package.about_problems(a)]
        sys.exit(f"{ABOUT.name} is incomplete; run `mise run feeds` in a terminal to fill it in:\n  " +
                 "\n  ".join(lacking))
    answered: dict[Publisher, package.About] = {p: ask(p, about[p]) for p in PUBLISHERS}
    save_about(answered)
    print(f"saved to {ABOUT.relative_to(ROOT)}")
    return answered


def sources(workbook: Path, ocdid_by_geoid: dict[str, str],
            ) -> dict[Publisher, tuple[rosters.RostersByJurisdiction, rosters.Problems]]:
    memberships, _ = civicpatch.load()
    ocdids = set(ocdid_by_geoid.values())
    tabs, cached = creyton.load(workbook), jurisdictional.load(ocdid_by_geoid)
    return {"creyton": (creyton.rosters(tabs, ocdid_by_geoid), creyton.bad_rows(tabs, ocdid_by_geoid)),
            "civicpatch": (civicpatch.rosters(memberships, ocdids), civicpatch.bad_rows(memberships, ocdids)),
            "jurisdictional": (jurisdictional.rosters(cached), jurisdictional.bad_rows(cached))}


def main(workbook: Path) -> None:
    about = complete_about()
    validator = Draft202012Validator(json.loads(SCHEMA.read_text()))
    time = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    found = sources(workbook, {p["geoid"]: p["ocdid"] for p in sample()})
    by_publisher = {p: {o: rosters.records(there) for o, there in mine.items()} for p, (mine, _) in found.items()}
    left_out = {p: rosters.joined(bad, rosters.refusals(mine)) for p, (mine, bad) in found.items()}
    for state in states():
        problems: dict[Publisher, rosters.Problems] = {}
        for level in LEVELS:
            if subjects := {p["ocdid"] for p in sample(state) if level_of(p["ocdid"]) == level}:
                for p, unsent in publish(state, level, subjects, by_publisher, about, validator, time).items():
                    mine = {o: lines for o, lines in left_out[p].items() if o in subjects}
                    problems[p] = rosters.joined(problems.get(p, {}), mine, unsent)
        (FEEDS / state / PROBLEMS).write_text(json.dumps(problems, indent=2) + "\n")
        for p, by_jurisdiction in problems.items():
            for ocdid, lines in by_jurisdiction.items():
                print(*(f"{p} {ocdid}: left out {line}" for line in lines), sep="\n")


def publish(state: str, level: Level, subjects: set[str], by_publisher: dict[Publisher, dict[str, list[Record]]],
            about: dict[Publisher, package.About], validator: Draft202012Validator, time: str) -> dict[Publisher, rosters.Problems]:
    unsent: dict[Publisher, rosters.Problems] = {}
    for publisher in PUBLISHERS:
        source = about[publisher].homepage
        mine = {o: r for o, r in by_publisher[publisher].items() if o in subjects}
        built = update_v1.build(publisher, source, mine, time)
        where = FEEDS / state / publisher / level
        new = history.changes(publisher, source, folder.read(where), built.events, time)
        problems = [p for e in new for p in update_v1.schema_problems(validator, e)]
        if problems:
            sys.exit(f"{state}/{publisher}/{level}: {len(problems)} schema problems, nothing written:\n  " +
                     "\n  ".join(problems[:20]))
        written = folder.append(where, publisher, about[publisher], new, time)
        changed = ", ".join(str(p.relative_to(ROOT)) for p in written) or "nothing new"
        print(f"{state}/{publisher}/{level}: {len(built.events)} rosters, {len(new)} changed -> {changed}")
        unsent[publisher] = built.left_out_by_subject
    return unsent


if __name__ == "__main__":
    workbook = Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else None
    if workbook is None or not workbook.is_file():
        sys.exit("set CREYTON_WORKBOOK to the Creyton workbook (.xlsx), e.g.\n"
                 '  export CREYTON_WORKBOOK=~/plans/civicpatch/civicpatch-publish-kit/"CA Jurisdiction Factory v0.1.xlsx"')
    main(workbook)
