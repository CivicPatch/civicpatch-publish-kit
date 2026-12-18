from datetime import UTC, datetime
from typing import cast

import duckdb
from civic_schemas.organization import Organization
from civic_schemas.person import OtherName, Person
from civic_schemas.post import Post, PostClassificationEnum
from civic_schemas.shared.image import Image

from places import ROOT
from publishers.membership import Membership
from publishers.rosters import (
    BadRow,
    Roster,
    RostersByJurisdiction,
    dates,
    division_conflicts,
    division_of_place,
    email_detail,
    identifiers,
    links,
    metadata,
    one_per_label,
    pages,
    person_id,
    phone_detail,
    post_id,
    refused,
    sourcing,
    web_url,
)

PARQUET = "https://cdn.civicpatch.org/parquet"
TABLES = ("memberships", "people", "posts", "roles", "organizations", "jurisdictions")
# The same query the open-data page runs; it names its columns as civicpatch's source records do.
QUERY = ROOT.parent.parent / "docs/research-notes/roster-comparison/civicpatch-current-memberships-ca.sql"

Row = dict[str, object]


def load(parquet_url_or_folder: str = PARQUET) -> tuple[list[Row], list[Row]]:
    con = duckdb.connect()
    if parquet_url_or_folder.startswith("https://"):
        con.execute("INSTALL httpfs; LOAD httpfs;")
    for table in TABLES:
        con.execute(f"CREATE VIEW {table} AS SELECT * FROM read_parquet('{parquet_url_or_folder}/{table}/data.parquet')")
    query = QUERY.read_text().rstrip().rstrip(";")
    memberships = con.sql(query)
    places = con.sql("""SELECT jurisdiction_ocdid AS ocdid, json_extract_string(data, '$.url') AS url
                        FROM jurisdictions WHERE state = 'ca'""")
    return rows(memberships), rows(places)


def rows(relation: duckdb.DuckDBPyRelation) -> list[Row]:
    return [dict(zip(relation.columns, values)) for values in relation.fetchall()]


def text(value: object) -> str:
    return "" if value is None else str(value).strip()


def texts(value: object) -> list[str]:
    cells = cast(list[object], value) if isinstance(value, list) else []
    return list(dict.fromkeys(found for cell in cells if (found := text(cell))))


def person(row: Row) -> Person:
    source_id, image, updated_at = text(row["person_id"]), text(row["image"]), row["updated_at"]
    emails = {email: email_detail(email) for email in texts(row["emails"])}
    urls = {url: web_url(url) for url in texts(row["urls"])}
    phones, image_url = map(phone_detail, texts(row["phones"])), web_url(image)
    return Person(
        id=person_id("civicpatch", source_id),
        name=text(row["name"]),
        other_names=[OtherName(name=name) for name in texts(row["other_names"])],
        contact_details=[d for d in (*emails.values(), *phones) if d],
        links=links(*urls.values()),
        image=Image(url=image_url) if image_url else None,
        updated_at=updated_at.astimezone(UTC) if isinstance(updated_at, datetime) else None,
        identifiers=identifiers("civicpatch", "person", source_id),
        reviews=[*(r for email, kept in emails.items() for r in refused("contact_details", email, kept)),
                 *(r for url, kept in urls.items() for r in refused("links", url, kept)),
                 *refused("image", image, image_url)])


def post_label(row: Row) -> str:
    return ", ".join(part for part in (text(row["role"]), text(row["division"])) if part)


def classification(ocdid: str, division: str) -> PostClassificationEnum | None:
    place = division_of_place(ocdid)
    if division == place:
        return PostClassificationEnum.AT_LARGE
    return PostClassificationEnum.DISTRICT if division.startswith(f"{place}/") else None


def post(ocdid: str, row: Row) -> Post:
    division = text(row["division_ocdid"])
    kind = classification(ocdid, division)
    return Post(
        label=post_label(row),
        role=text(row["role"]) or None,
        classification=kind,
        division_id=division if kind is PostClassificationEnum.DISTRICT else None,
        identifiers=identifiers("civicpatch", "post", text(row["post_id"])))


def membership(row: Row, organization: Organization) -> Membership:
    # Constraint: a membership here is one civicpatch hasn't closed, so even an end_date already past is a term's end.
    when = dates(term_start=text(row["start_date"]), term_end=text(row["end_date"]))
    sources = {url: web_url(url) for url in texts(row["source_urls"])}
    return Membership(
        person_id=person_id("civicpatch", text(row["person_id"])),
        organization_id=organization.id,
        post_id=post_id(organization, post_label(row)),
        role=text(row["role"]) or None,
        label=text(row["label"]) or None,
        partial_term_start_date=when.term_start,
        partial_term_end_date=when.term_end,
        sourcing=sourcing("civicpatch", "label", pages(*sources.values())),
        reviews=[*when.reviews, *(r for url, kept in sources.items() for r in refused("sourcing", url, kept))],
        metadata=metadata(labels=texts(row["source_labels"])))


def roster(ocdid: str, rows: list[Row]) -> Roster:
    posts = [post(ocdid, r) for r in rows if post_label(r)]
    outside = {given: refused("posts.division_id", given, classification(ocdid, given), "outside_place")
               for given in (text(r["division_ocdid"]) for r in rows)}
    organization = Organization(
        jurisdiction_id=ocdid,
        name=text(rows[0]["organization_name"]),
        url=None,
        posts=one_per_label(posts),
        identifiers=identifiers("civicpatch", "organization", text(rows[0]["organization_id"])),
        reviews=[*(r for found in outside.values() for r in found), *division_conflicts(posts)])
    holders = {text(r["person_id"]): r for r in rows}
    return Roster(organization=organization, people=tuple(person(r) for r in holders.values()),
                  memberships=tuple(membership(r, organization) for r in rows))


def row_problem(row: Row) -> str:
    missing = [name for name in ("person_id", "name", "organization_id", "organization_name") if not text(row[name])]
    return f"no {', '.join(missing)}" if missing else ""


def bad_rows(memberships: list[Row], ocdids: set[str]) -> list[BadRow]:
    def who(row: Row) -> str:
        return text(row["name"]) or text(row["person_id"]) or text(row["label"]) or "a row"

    return [BadRow(text(row["subject"]), f"{who(row)}: {why}", text(row["organization_id"]), text(row["organization_name"]))
            for row in memberships if text(row["subject"]) in ocdids and (why := row_problem(row))]


def answered(places: list[Row], ocdids: set[str]) -> frozenset[str]:
    return frozenset(text(p["ocdid"]) for p in places) & ocdids


def rosters(memberships: list[Row], ocdids: set[str]) -> RostersByJurisdiction:
    by_organization: dict[tuple[str, str], list[Row]] = {}
    for row in memberships:
        if text(row["subject"]) in ocdids and not row_problem(row):
            by_organization.setdefault((text(row["subject"]), text(row["organization_id"])), []).append(row)
    out: RostersByJurisdiction = {}
    for (ocdid, _), rows in by_organization.items():
        out.setdefault(ocdid, []).append(roster(ocdid, rows))
    return out


def websites(places: list[Row], ocdids: set[str]) -> dict[str, str]:
    """Each place's own website."""
    return {text(p["ocdid"]): text(p["url"]) for p in places if text(p["ocdid"]) in ocdids}
