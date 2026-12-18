from dataclasses import replace
from pathlib import Path

import openpyxl
from civic_schemas.organization import Organization, OrganizationClassificationEnum
from civic_schemas.person import OtherName, Person
from civic_schemas.post import Post, PostClassificationEnum, SelectionEnum, Term
from civic_schemas.shared.image import Image
from civic_schemas.shared.review import Review
from civic_schemas.shared.source import Source

from labels import DIVISION
from publishers.membership import Membership
from publishers.rosters import (
    ASSUMED_SOURCE_TYPE,
    BadRow,
    Roster,
    RostersByJurisdiction,
    dates,
    division_conflicts,
    division_of_place,
    email_detail,
    full_date,
    identifiers,
    links,
    metadata,
    one_per_label,
    person_id,
    phone_detail,
    post_id,
    refused,
    sourcing,
    web_url,
)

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
        blank: Row = {h: None for h in head}  # Constraint: openpyxl ends a row at its last filled cell.
        tabs[name] = [blank | dict(zip(head, row)) for row in rows if any(cell not in (None, "") for cell in row)]
    return tabs


def by(rows: list[Row], key: str) -> dict[str, Row]:
    return {text(row[key]): row for row in rows}


def leadership(rows: list[Row], offices: dict[str, Row]) -> dict[str, list[Row]]:
    held: dict[str, list[Row]] = {}
    for row in rows:
        office_type = text(offices.get(text(row["office_id"]), {}).get("office_type"))
        if (text(row["status"]) in ("CURRENT", "ACTIVE") and text(row["role_type"]) != office_type
                and text(row["role_title"])):
            held.setdefault(text(row["person_id"]), []).append(row)
    return held


def division_text(ocd_division_id: str) -> str:
    """ "District 3" from an OCD division id, or "" when it names a whole government."""
    kind, _, value = ocd_division_id.rsplit("/", 1)[-1].partition(":")
    word = DIVISION_WORDS.get(kind)
    return f"{word} {value}" if word and value else ""


def division_in(text: str) -> str:
    """ "District 3" out of any text that names one ("Vacaville City Council District 3"), else ""."""
    found = DIVISION.search(text)
    return f"{found.group(1).title()} {found.group(2)}" if found else ""


def office_division(division: Row) -> str:
    """The division part of a label: from the OCD id when there is one, else out of the division's name."""
    if text(division.get("division_type")) in ("", "municipality"):
        return ""
    name = text(division.get("name"))
    return division_text(text(division.get("ocd_division_id"))) or division_in(name) or name


def ids(value: object) -> list[str]:
    """A `source_ids` cell: ids separated by ";" (or ",")."""
    return [i.strip() for i in text(value).replace(",", ";").split(";") if i.strip()]


def sources(evidence: dict[str, Row], *source_ids: object) -> dict[str, Source]:
    cited = next((found for found in [ids(cell) for cell in source_ids] if found), list[str]())
    return {i: source(evidence[i]) for i in cited if i in evidence}


def source(row: Row) -> Source:
    return Source(
        source_name=text(row["publisher"]),
        source_type=ASSUMED_SOURCE_TYPE,
        source_url=web_url(text(row["url"])),
        source_description=text(row["title"]) or None,
        publication_date=full_date(text(row["published_at"])),
        retrieval_date=full_date(text(row["accessed_at"])))


def government_name(place: Row) -> str:
    """The place's government, e.g. "City of Vacaville": the organization of an official no body holds (a clerk)."""
    kind, name = text(place.get("municipal_type")), text(place.get("name"))
    return f"{kind} of {name}" if kind and name else name


def division_ocdid(ocdid: str, creyton_id: str) -> str | None:
    # Constraint: Creyton writes "place:apple-valley"; the place's own id has it as Open Civic Data does.
    place = division_of_place(ocdid)
    _, has_place, below = creyton_id.partition("/place:")
    fixed = "/".join([place, *below.split("/")[1:]]) if has_place and "/place:" in place else creyton_id
    return fixed if fixed.startswith(f"{place}/") else None


def whole_place(division: Row) -> bool:
    return text(division.get("division_type")) == "municipality"


def refused_division(ocdid: str, division: Row) -> list[Review]:
    if whole_place(division):
        return []
    given = text(division.get("ocd_division_id"))
    return refused("posts.division_id", given, division_ocdid(ocdid, given), "outside_place")


def classification(body: Row) -> OrganizationClassificationEnum:
    council = text(body.get("body_type")).endswith("_COUNCIL")
    return OrganizationClassificationEnum.LEGISLATIVE_BODY if council else OrganizationClassificationEnum.GOVERNMENT


def person(row: Row, evidence: dict[str, Row]) -> Person:
    source_id, email, image = text(row["person_id"]), text(row["email"]), text(row["image_url"])
    email_kept, phone, image_url = email_detail(email), phone_detail(text(row["phone"])), web_url(image)
    return Person(
        id=person_id("creyton", source_id),
        name=text(row["canonical_name"]),
        given_name=text(row["given_name"]) or None,
        family_name=text(row["family_name"]) or None,
        other_names=[OtherName(name=n.strip()) for n in text(row["aliases"]).split(";") if n.strip()],
        contact_details=[d for d in (email_kept, phone) if d],
        image=Image(url=image_url) if image_url else None,
        updated_at=full_date(text(row["row_updated_at"])),
        identifiers=identifiers("creyton", "person", source_id),
        sourcing=sourcing("creyton", "name", sources(evidence, row["source_ids"])),
        reviews=refused("contact_details", email, email_kept) + refused("image", image, image_url))


def whole_number(value: object) -> int | None:
    try:
        return int(float(text(value)))
    except ValueError:
        return None


def post_label(office: Row, division: Row) -> str:
    name, where = text(office["office_name"]), office_division(division)
    return name if where.lower() in name.lower() else f"{name}, {where}"


def office_role(office: Row) -> str:
    return text(office["office_type"]).replace("_", " ").title()


def post(ocdid: str, office: Row, division: Row) -> Post:
    district = PostClassificationEnum.DISTRICT if division else None
    elected = text(office["selection_method"]).startswith("ELECTED")
    return Post(
        label=post_label(office, division),
        role=office_role(office) or None,
        classification=PostClassificationEnum.AT_LARGE if whole_place(division) else district,
        division_id=None if whole_place(division) else division_ocdid(ocdid, text(division.get("ocd_division_id"))),
        selection=SelectionEnum.ELECTED if elected else None,
        maximum_memberships=whole_number(office["seats"]) or 1,
        term=Term(length_years=whole_number(office["term_length_years"]), description=text(office["term_rule"]) or None),
        links=links(web_url(text(office["official_url"]))),
        valid_from=full_date(text(office["valid_from"])),
        valid_to=full_date(text(office["valid_to"])),
        identifiers=identifiers("creyton", "office", text(office["office_id"])))


def term_problem(term: Row, people: dict[str, Row], offices: dict[str, Row], bodies: dict[str, Row]) -> str:
    person_id, office_id, body_id = text(term["person_id"]), text(term["office_id"]), text(term["body_id"])
    if not person_id or person_id not in people:
        return f"its person {person_id!r} isn't in the workbook"
    if not text(people[person_id]["canonical_name"]):
        return "its person has no name"
    if not office_id or office_id not in offices:
        return f"its office {office_id!r} isn't in the workbook"
    if not text(offices[office_id]["office_name"]):
        return "its office has no name"
    if body_id and body_id not in bodies:
        return f"its body {body_id!r} isn't in the workbook"
    return "" if text(term["title"]) else "no title"


def bad_rows(tabs: Tabs, ocdid_by_geoid: dict[str, str]) -> list[BadRow]:
    places = {text(j["jurisdiction_id"]): j for j in tabs["01_Jurisdiction"] if text(j["geoid"]) in ocdid_by_geoid}
    people, offices = by(tabs["05_Person"], "person_id"), by(tabs["04_Office"], "office_id")
    bodies = by(tabs["03_Body"], "body_id")

    def place_of(row: Row) -> Row:
        return places.get(text(row["jurisdiction_id"]), {})

    def bad(row: Row, what: str) -> BadRow:
        return BadRow(ocdid_by_geoid[text(place_of(row)["geoid"])], what)

    def held(term: Row, why: str) -> BadRow:
        body_id = text(term["body_id"])
        name = text(bodies.get(body_id, {}).get("name")) or body_id or government_name(place_of(term))
        return replace(bad(term, f"{text(term['role_term_id'])}: {why}"), holds=body_id or name, organization_name=name)

    terms = [t for t in tabs["06_RoleTerm"] if text(t["status"]) == "CURRENT"]
    holders = {text(t["person_id"]) for t in terms}
    leaders = leadership(tabs["07_LeadershipRole"], offices)
    return [
        *(held(t, why) for t in terms if place_of(t) and (why := term_problem(t, people, offices, bodies))),
        *(bad(o, f"{text(o['office_id'])}: a vacant office with no name") for o in tabs["04_Office"]
          if place_of(o) and text(o["occupancy_status"]) == "VACANT" and not text(o["office_name"])),
        *(bad(role, f"{leader}, {text(role['role_title'])}: no current term") for leader, roles in leaders.items()
          if leader not in holders for role in roles if place_of(role))]


def answered(tabs: Tabs, ocdid_by_geoid: dict[str, str]) -> frozenset[str]:
    return frozenset(ocdid_by_geoid[g] for j in tabs["01_Jurisdiction"] if (g := text(j["geoid"])) in ocdid_by_geoid)


def leadership_post(role: Row) -> Post:
    return Post(label=text(role["role_title"]), role=text(role["role_title"]), concurrent=True,
                classification=PostClassificationEnum.AT_LARGE, selection=SelectionEnum.APPOINTED)


def leadership_membership(role: Row, organization: Organization, evidence: dict[str, Row]) -> Membership:
    title, when = text(role["role_title"]), dates(term_start=text(role["valid_from"]), term_end=text(role["valid_to"]))
    return Membership(
        person_id=person_id("creyton", text(role["person_id"])),
        organization_id=organization.id,
        post_id=post_id(organization, title),
        role=title,
        label=title,
        partial_term_start_date=when.term_start,
        partial_term_end_date=when.term_end,
        updated_at=full_date(text(role["row_updated_at"])),
        identifiers=identifiers("creyton", "leadership", text(role["leadership_id"])),
        sourcing=sourcing("creyton", "label", sources(evidence, role["source_ids"])),
        reviews=when.reviews,
        metadata=metadata(confidence=text(role["confidence"])))


def rosters(tabs: Tabs, ocdid_by_geoid: dict[str, str]) -> RostersByJurisdiction:
    jurisdictions = {text(j["jurisdiction_id"]): j for j in tabs["01_Jurisdiction"]
                     if text(j["geoid"]) in ocdid_by_geoid}
    people, offices = by(tabs["05_Person"], "person_id"), by(tabs["04_Office"], "office_id")
    divisions, bodies = by(tabs["02_Division"], "division_id"), by(tabs["03_Body"], "body_id")
    evidence = by(tabs["08_SourceEvidence"], "source_id")
    leaders = leadership(tabs["07_LeadershipRole"], offices)

    def division_of(office: Row) -> Row:
        return divisions.get(text(office["represented_division_id"]), {})

    def membership(term: Row, organization: Organization) -> Membership:
        # Constraint: only rows Creyton calls CURRENT get here, so its dates are the term's: valid_to is no departure.
        office, title = offices[text(term["office_id"])], text(term["title"])
        when = dates(term_start=text(term["valid_from"]), term_end=text(term["valid_to"]))
        return Membership(
            person_id=person_id("creyton", text(term["person_id"])),
            organization_id=organization.id,
            post_id=post_id(organization, post_label(office, division_of(office))),
            role=office_role(office) or title,
            label=", ".join(part for part in (title, office_division(division_of(office))) if part),
            partial_term_start_date=when.term_start,
            partial_term_end_date=when.term_end,
            updated_at=full_date(text(term["row_updated_at"])),
            identifiers=identifiers("creyton", "role_term", text(term["role_term_id"])),
            sourcing=sourcing("creyton", "label", sources(evidence, term["source_ids"],
                                               people[text(term["person_id"])]["source_ids"])),
            reviews=when.reviews,
            metadata=metadata(selection_date=text(term["selection_date"]), confidence=text(term["confidence"])))

    def roster(place: Row, body_id: str, terms: list[Row], vacant: list[Row]) -> Roster:
        ocdid, body = ocdid_by_geoid[text(place["geoid"])], bodies.get(body_id, {})
        holders = dict.fromkeys(text(t["person_id"]) for t in terms)
        roles = [role for holder in holders for role in leaders.get(holder, [])]
        listed = [*(offices[text(t["office_id"])] for t in terms), *vacant]
        posts = [*(post(ocdid, o, division_of(o)) for o in listed), *map(leadership_post, roles)]
        outside = {text(o["office_id"]): refused_division(ocdid, division_of(o)) for o in listed}
        organization = Organization(
            jurisdiction_id=ocdid,
            name=text(body.get("name")) or government_name(place),
            classification=classification(body),
            url=web_url(text(body.get("official_url"))),
            posts=one_per_label(posts),
            updated_at=full_date(text(body.get("row_updated_at"))),
            identifiers=identifiers("creyton", "body", body_id),
            sourcing=sourcing("creyton", "name", sources(evidence, body.get("source_ids"))),
            reviews=[*(r for found in outside.values() for r in found), *division_conflicts(posts)])
        return Roster(organization=organization, people=tuple(person(people[h], evidence) for h in holders),
                      memberships=(*(membership(t, organization) for t in terms),
                                   *(leadership_membership(r, organization, evidence) for r in roles)))

    def by_body(rows: list[Row], column: str, value: str) -> dict[tuple[str, str], list[Row]]:
        found: dict[tuple[str, str], list[Row]] = {}
        for row in rows:
            if text(row["jurisdiction_id"]) in jurisdictions and text(row[column]) == value:
                found.setdefault((text(row["jurisdiction_id"]), text(row["body_id"])), []).append(row)
        return found

    vacant = by_body([o for o in tabs["04_Office"] if text(o["office_name"])], "occupancy_status", "VACANT")
    good_terms = [t for t in tabs["06_RoleTerm"] if not term_problem(t, people, offices, bodies)]
    out: RostersByJurisdiction = {}
    for (jurisdiction_id, body_id), terms in by_body(good_terms, "status", "CURRENT").items():
        place = jurisdictions[jurisdiction_id]
        out.setdefault(ocdid_by_geoid[text(place["geoid"])], []).append(
            roster(place, body_id, terms, vacant.get((jurisdiction_id, body_id), [])))
    return out
