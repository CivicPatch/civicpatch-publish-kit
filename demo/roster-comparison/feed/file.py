import os
from pathlib import Path

from pydantic import ValidationError

from publishers.rosters import Roster


def lines(rosters: list[Roster]) -> str:
    return "".join(roster.model_dump_json(exclude_none=True) + "\n" for roster in rosters)


def parsed(text: str, name: str = "line") -> list[Roster]:
    out: list[Roster] = []
    # Constraint: not splitlines(), which also splits inside a JSON string, at U+2028.
    for number, line in enumerate(text.split("\n"), start=1):
        if line.strip():
            try:
                out.append(Roster.model_validate_json(line))
            except ValidationError as error:
                raise ValueError(f"{name}:{number}: {error}") from error
    return out


def read(path: Path) -> list[Roster]:
    return parsed(path.read_text(encoding="utf-8"), path.name) if path.exists() else []


def replace(path: Path, rosters: list[Roster]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    whole = path.with_name(f"{path.name}.part")
    whole.write_text(lines(rosters), encoding="utf-8")
    os.replace(whole, path)
