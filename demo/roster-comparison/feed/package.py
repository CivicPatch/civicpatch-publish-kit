"""A feed's `datapackage.json`: who the feed is from, and the files it lists. Pure."""

import json
from dataclasses import dataclass, fields
from typing import cast

from feed.update_v1 import Json
from model import Publisher

UPDATES = "updates"
# Without `$schema`, a reader takes a package for Data Package v1 (datapackage.org/standard/data-package).
PROFILE = "https://datapackage.org/profiles/2.0/datapackage.json"


@dataclass(frozen=True)
class About:
    """Who a feed is from and on what terms: its datapackage's title, homepage, contact (the feed rules ask for
    all of them) and the license of the data, as the source states it."""
    title: str
    homepage: str
    contact_name: str
    contact_email: str
    organization: str
    license_name: str  # an Open Definition id, e.g. ODbL-1.0
    license_url: str


def about_problems(about: About) -> list[str]:
    """What is missing or wrong in a feed's About."""
    problems = [f"{f.name} is empty" for f in fields(about) if not getattr(about, f.name).strip()]
    if about.homepage and not about.homepage.startswith("https://"):
        problems.append("homepage must start with https://")
    if about.contact_email and "@" not in about.contact_email:
        problems.append("contact_email is not an email address")
    if about.license_url and not about.license_url.startswith("https://"):
        problems.append("license_url must start with https://")
    return problems


def datapackage(publisher: Publisher, about: About, files: list[str]) -> Json:
    return {"$schema": PROFILE, "name": publisher, "title": about.title,
            "description": f"Roster updates from {about.title}, for civicpatch.", "homepage": about.homepage,
            "contributors": [{"title": about.contact_name, "email": about.contact_email,
                              "organization": about.organization}],
            "licenses": [{"name": about.license_name, "path": about.license_url}],
            "resources": [{"name": UPDATES, "format": "jsonl", "path": files}]}


@dataclass(frozen=True)
class Credit:
    """What a page made from a feed says about where its data came from."""
    title: str
    homepage: str
    license_name: str  # "" when the feed states none
    license_url: str


def text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def credit(package: str) -> Credit:
    """The feed's title, homepage and first license, out of its `datapackage.json`."""
    parsed: object = json.loads(package)
    doc = cast(Json, parsed) if isinstance(parsed, dict) else {}
    found = doc.get("licenses")
    licenses = cast(list[object], found) if isinstance(found, list) else []
    first = cast(Json, licenses[0]) if licenses and isinstance(licenses[0], dict) else {}
    return Credit(text(doc.get("title")), text(doc.get("homepage")), text(first.get("name")), text(first.get("path")))


def listed(package: str) -> list[str]:
    """The files the `updates` resource lists, oldest first."""
    parsed: object = json.loads(package)
    found = cast(Json, parsed).get("resources") if isinstance(parsed, dict) else None
    resources = cast(list[object], found) if isinstance(found, list) else []
    for resource in resources:
        if isinstance(resource, dict) and cast(Json, resource).get("name") == UPDATES:
            path = cast(Json, resource).get("path")
            paths = [path] if isinstance(path, str) else cast(list[object], path) if isinstance(path, list) else []
            return [p for p in paths if isinstance(p, str)]
    return []
