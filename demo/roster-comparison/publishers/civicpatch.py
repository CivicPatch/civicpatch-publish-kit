"""civicpatch's open data: `load` runs the source-record query over its public Parquet, `records` maps rows (pure)."""


import duckdb

from model import Record
from places import ROOT

PARQUET = "https://cdn.civicpatch.org/parquet"
TABLES = ("memberships", "people", "posts", "roles", "organizations", "jurisdictions")
# The same query the open-data page runs; it names its columns as civicpatch's source records do.
QUERY = ROOT.parent.parent / "docs/research-notes/roster-comparison/civicpatch-current-seats-ca.sql"

Row = dict[str, object]


def load(parquet: str = PARQUET) -> tuple[list[Row], list[Row]]:
    """(the query's rows, each with its place's geoid; every CA place's geoid and website). `parquet` is the open
    data's address, or a local folder of the same shape (`<table>/data.parquet`)."""
    con = duckdb.connect()
    if parquet.startswith("https://"):
        con.execute("INSTALL httpfs; LOAD httpfs;")
    for table in TABLES:
        con.execute(f"CREATE VIEW {table} AS SELECT * FROM read_parquet('{parquet}/{table}/data.parquet')")
    query = QUERY.read_text().rstrip().rstrip(";")
    seats = con.sql(f"""SELECT json_extract_string(j.data, '$.geoid') AS geoid, q.*
                        FROM ({query}) q JOIN jurisdictions j ON j.jurisdiction_ocdid = q.subject""")
    places = con.sql("""SELECT json_extract_string(data, '$.geoid') AS geoid, json_extract_string(data, '$.url') AS url
                        FROM jurisdictions WHERE state = 'ca'""")
    return rows(seats), rows(places)


def rows(relation: duckdb.DuckDBPyRelation) -> list[Row]:
    return [dict(zip(relation.columns, values)) for values in relation.fetchall()]


def text(value: object) -> str:
    return "" if value is None else str(value).strip()


def records(seats: list[Row], geoids: set[str]) -> dict[str, list[Record]]:
    out: dict[str, list[Record]] = {}
    for row in seats:
        geoid = text(row["geoid"])
        if geoid in geoids:
            out.setdefault(geoid, []).append(Record(
                name=text(row["name"]), label=text(row["label"]), organization_name=text(row["organization_name"]),
                source_url=text(row["source_url"]), email=text(row["email"]), phone=text(row["phone"]),
                url=text(row["url"]), image=text(row["image"]),
                start_date=text(row["start_date"]), end_date=text(row["end_date"])))
    return out


def websites(places: list[Row], geoids: set[str]) -> dict[str, str]:
    """Each place's own website."""
    return {text(p["geoid"]): text(p["url"]) for p in places if text(p["geoid"]) in geoids}
