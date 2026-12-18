"""Creyton's "CA Jurisdiction Factory" workbook: `load` reads the tabs, `records` turns them into records (pure)."""

from pathlib import Path

import openpyxl

from labels import DIVISION
from model import Record

# civicpatch's division rule: _DIVISION_LABELS in civicpatch-tools civicpatch.org/src/core/membership_label.py.
DIVISION_WORDS = {"ward": "Ward", "council_district": "District", "district": "District",
                  "precinct": "Precinct", "subdistrict": "Subdistrict"}

Row = dict[str, object]
Tabs = dict[str, list[Row]]
TABS = ("01_Jurisdiction", "02_Division", "03_Body", "04_Office", "05_Person", "06_RoleTerm", "07_LeadershipRole",
        "08_SourceEvidence")


def text(value: object) -> str:
    return "" if value is None or value == "None" else str(value).strip()


def load(workbook: Path) -> Tabs:
    """Every tab this module reads, one dict per non-blank row."""
    book = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    tabs: Tabs = {}
    for name in TABS:
        rows = book[name].iter_rows(values_only=True)
        head = [text(h) for h in next(rows)]
        tabs[name] = [dict(zip(head, row)) for row in rows if any(cell not in (None, "") for cell in row)]
    return tabs


def by(rows: list[Row], key: str) -> dict[str, Row]:
    return {text(row[key]): row for row in rows}


def leadership(rows: list[Row]) -> dict[str, list[str]]:
    """Each person's current leadership titles (Mayor, Vice Mayor …)."""
    titles: dict[str, list[str]] = {}
    for row in rows:
        if text(row["status"]) in ("CURRENT", "ACTIVE"):
            titles.setdefault(text(row["person_id"]), []).append(text(row["role_title"]))
    return titles


def division_text(ocd_division_id: str) -> str:
    """ "District 3" from an OCD division id, or "" when it names a whole government."""
    kind, _, value = ocd_division_id.rsplit("/", 1)[-1].partition(":")
    word = DIVISION_WORDS.get(kind)
    return f"{word} {value}" if word and value else ""


def division_in(text: str) -> str:
    """ "District 3" out of any text that names one ("Vacaville City Council District 3"), else ""."""
    found = DIVISION.search(text)
    return f"{found.group(1).title()} {found.group(2)}" if found else ""


def seat_division(division: Row) -> str:
    """The division part of a label: from the OCD id when there is one, else out of the division's name."""
    if text(division.get("division_type")) in ("", "municipality"):
        return ""
    name = text(division.get("name"))
    return division_text(text(division.get("ocd_division_id"))) or division_in(name) or name


def label(title: str, leaders: list[str], division: str) -> str:
    """The term's title, then any leadership title it doesn't already say, then the division."""
    extra = [lead for lead in leaders if lead.lower() not in title.lower()]
    return ", ".join(part for part in (title, *extra, division) if part)


def ids(value: object) -> list[str]:
    """A `source_ids` cell: ids separated by ";" (or ",")."""
    return [i.strip() for i in text(value).replace(",", ";").split(";") if i.strip()]


def source_url(evidence: dict[str, str], *source_ids: object) -> str:
    """The first URL among the sources cited, the term's own before the person's (08_SourceEvidence)."""
    return next((evidence[i] for cell in source_ids for i in ids(cell) if evidence.get(i)), "")


def government_name(place: Row) -> str:
    """The place's government, e.g. "City of Vacaville": the organization of an official no body holds (a clerk)."""
    kind, name = text(place.get("municipal_type")), text(place.get("name"))
    return f"{kind} of {name}" if kind and name else name


def records(tabs: Tabs, geoids: set[str]) -> dict[str, list[Record]]:
    """Every current role term at the given places, keyed by GEOID."""
    places = {text(j["jurisdiction_id"]): j for j in tabs["01_Jurisdiction"] if text(j["geoid"]) in geoids}
    people, offices = by(tabs["05_Person"], "person_id"), by(tabs["04_Office"], "office_id")
    divisions, bodies = by(tabs["02_Division"], "division_id"), by(tabs["03_Body"], "body_id")
    evidence = {text(e["source_id"]): text(e["url"]) for e in tabs["08_SourceEvidence"]}
    leaders = leadership(tabs["07_LeadershipRole"])
    out: dict[str, list[Record]] = {}
    for term in tabs["06_RoleTerm"]:
        place = places.get(text(term["jurisdiction_id"]))
        if place is None or text(term["status"]) != "CURRENT":
            continue
        person = people.get(text(term["person_id"]), {})
        office = offices.get(text(term["office_id"]), {})
        division = divisions.get(text(office.get("represented_division_id")), {})
        out.setdefault(text(place["geoid"]), []).append(Record(
            name=text(person.get("canonical_name")),
            label=label(text(term["title"]), leaders.get(text(term["person_id"]), []), seat_division(division)),
            organization_name=text(bodies.get(text(term["body_id"]), {}).get("name")) or government_name(place),
            source_url=source_url(evidence, term.get("source_ids"), person.get("source_ids")),
            email=text(person.get("email")), phone=text(person.get("phone")), image=text(person.get("image_url")),
            start_date=text(term["valid_from"]), end_date=text(term["valid_to"])))
    return out
