from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import cast

import yaml

from model import Publisher
from places import ROOT

ABOUT = ROOT / "feeds.yaml"


@dataclass(frozen=True)
class About:
    title: str
    homepage: str
    license_name: str
    license_url: str


# Constraint: a default license only where the source states one; civicpatch's open data and Creyton's workbook don't.
DEFAULTS: dict[Publisher, About] = {
    "creyton": About("Creyton CA Jurisdiction Factory", "", "", ""),
    "civicpatch": About("civicpatch open data", "https://civicpatch.org", "", ""),
    "jurisdictional": About("jurisdictional.org", "https://jurisdictional.org", "ODbL-1.0",
                            "https://opendatacommons.org/licenses/odbl/1-0/"),
}


def problems(about: About) -> list[str]:
    found = [f"{f.name} is empty" for f in fields(about) if not getattr(about, f.name).strip()]
    return found + [f"{name} must start with https://" for name in ("homepage", "license_url")
                    if getattr(about, name) and not getattr(about, name).startswith("https://")]


def _saved(path: Path) -> dict[Publisher, dict[str, object]]:
    loaded: object = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    return cast(dict[Publisher, dict[str, object]], loaded or {})


def read(path: Path = ABOUT) -> dict[Publisher, About]:
    saved = _saved(path)

    def about(publisher: Publisher, default: About) -> About:
        given = saved.get(publisher) or {}
        return About(**{f.name: str(given.get(f.name) or getattr(default, f.name)) for f in fields(About)})

    return {publisher: about(publisher, default) for publisher, default in DEFAULTS.items()}


def save(about: dict[Publisher, About], path: Path = ABOUT) -> None:
    # Constraint: the file can hold more than About (contacts): those lines are kept.
    saved = _saved(path)
    entries = {**saved, **{p: {**(saved.get(p) or {}), **asdict(a)} for p, a in about.items()}}
    path.write_text(yaml.safe_dump(entries, sort_keys=False, allow_unicode=True), encoding="utf-8")
