from pathlib import Path

import pytest
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post

from feed import file, history
from publishers import about, publish
from publishers.membership import Membership
from publishers.rosters import BadRow, Reading, Roster, identifiers, person_id, post_id

PLACE, OTHER = (f"ocd-jurisdiction/country:us/state:ca/place:{p}/government" for p in "xy")


def council(*names: str, name: str = "City Council", place: str = PLACE, start: str = "") -> Roster:
    organization = Organization(jurisdiction_id=place, name=name, url=None, posts=[Post(label="Member", maximum_memberships=9)],
                                identifiers=identifiers("x", "body", name.split()[-1]))
    people = tuple(Person(id=person_id("x", n), name=n) for n in names)
    return Roster(organization=organization, people=people, memberships=tuple(
        Membership(person_id=person_id("x", n), organization_id=organization.id, post_id=post_id(organization, "Member"),
                   label="Member", partial_term_start_date=start) for n in names))


def reading(*rosters: Roster, bad: tuple[BadRow, ...] = (), answered: tuple[str, ...] = (PLACE, OTHER)) -> Reading:
    by_place: dict[str, list[Roster]] = {}
    for roster in rosters:
        by_place.setdefault(str(roster.organization.jurisdiction_id), []).append(roster)
    return Reading(by_place, list(bad), frozenset(answered))


def names(rosters: list[Roster]) -> list[tuple[str, list[str]]]:
    return [(r.organization.name, [p.name for p in r.people]) for r in rosters]


def test_one_left_one_joined_one_changed_then_nothing(tmp_path: Path):
    path = tmp_path / "ca" / "x" / "local.jsonl"
    assert "2 joined" in publish.publish(path, reading(council("Ana", "Bo")))
    second = reading(council("Ana", "Cy", start="2022"))
    assert publish.publish(path, second) == "1 organizations, 1 joined, 1 left, 1 changed"
    stamp = path.stat().st_mtime_ns
    assert publish.publish(path, second) == "1 organizations, nothing changed"
    assert path.stat().st_mtime_ns == stamp
    changes = history.changes([council("Ana", "Bo")], file.read(path))
    assert (changes.joined, changes.left, changes.changed) == (["Cy"], ["Bo"], ["Ana"])


def test_an_organization_gone_from_the_source_gets_an_empty_line_and_keeps_it():
    last = [council("Ana"), council("Bo", name="Parks Board")]
    after = history.updated(last, reading(council("Ana")))
    assert names(after) == [("Parks Board", []), ("City Council", ["Ana"])]
    assert after[0].memberships == () and after[0].organization.posts == []
    assert history.updated(after, reading(council("Ana"))) == after


def test_an_organization_with_a_bad_person_row_keeps_its_last_line_and_the_others_are_replaced():
    last = [council("Ana", "Bo"), council("Cy", name="Parks Board")]
    now = reading(council("Ana"), council("Di", name="Parks Board"), bad=(BadRow(PLACE, "Bo: no title", "Council"),))
    assert names(history.updated(last, now)) == [("Parks Board", ["Di"]), ("City Council", ["Ana", "Bo"])]
    assert names(history.updated([], now)) == [("Parks Board", ["Di"])]


def test_a_bad_row_that_names_no_organization_holds_its_whole_place_and_one_that_holds_nothing_holds_nothing():
    last = [council("Ana"), council("Cy", place=OTHER)]
    now = (council("Bo"), council("Di", place=OTHER))
    held = reading(*now, bad=(BadRow(PLACE, "a row with no body", ""), BadRow(OTHER, "a leader with no term")))
    assert names(history.updated(last, held)) == [("City Council", ["Ana"]), ("City Council", ["Di"])]


def test_a_place_the_source_failed_to_return_keeps_its_lines():
    last = [council("Ana"), council("Bo", place=OTHER)]
    assert names(history.updated(last, reading(answered=(OTHER,)))) == [("City Council", ["Ana"]), ("City Council", [])]


def test_a_renamed_organization_is_still_the_same_one():
    after = history.updated([council("Ana")], reading(council("Ana", name="X City Council")))
    assert names(after) == [("X City Council", ["Ana"])]


def test_a_write_that_fails_halfway_leaves_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "local.jsonl"
    file.replace(path, [council("Ana")])
    write = Path.write_text

    def full_disk(self: Path, data: str, encoding: str | None = None) -> int:
        write(self, data[:40], encoding=encoding)
        raise OSError("no space left")

    monkeypatch.setattr(Path, "write_text", full_disk)
    with pytest.raises(OSError):
        file.replace(path, [council("Bo")])
    assert names(file.read(path)) == [("City Council", ["Ana"])]


def test_a_file_reads_back_as_written_and_a_bad_line_is_named():
    written = [council("Ana\u2028Silva", start="2022-06"), council()]
    assert file.parsed(file.lines(written)) == written
    with pytest.raises(ValueError, match="local.jsonl:2"):
        file.parsed(file.lines([council("Ana")]) + "{}\n", "local.jsonl")


def test_a_levels_file_holds_only_its_own_places():
    both = reading(council("Ana"), council("Bo", place=OTHER), bad=(BadRow(OTHER, "bad", ""),))
    mine = publish.within(both, {PLACE})
    assert (list(mine.rosters), mine.bad_rows, mine.answered) == ([PLACE], [], {PLACE})


def test_a_license_is_read_from_the_settings_and_a_missing_one_is_asked_for(tmp_path: Path):
    path = tmp_path / "feeds.yaml"
    path.write_text("creyton:\n  title: Creyton\n  homepage: http://x.example\n  license_name:\n  contact_email: c@x.example\n")
    found = about.read(path)
    assert about.problems(found["creyton"]) == [
        "license_name is empty", "license_url is empty", "homepage must start with https://"]
    assert (found["jurisdictional"].license_name, about.problems(found["jurisdictional"])) == ("ODbL-1.0", [])
    about.save(found, path)
    assert about.read(path) == found and "contact_email: c@x.example" in path.read_text()
