"""Labels as compared. Pure.

No role vocabulary: two titles agree only when they are the same words, case, spacing and punctuation aside.
"""

import re

DIVISION = re.compile(r"\b(district|ward|precinct|subdistrict)\s*(\w+)", re.IGNORECASE)
_EMPTY_BRACKETS = re.compile(r"\(\s*\)")


def normal(label: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", label).casefold().split())


def title(label: str) -> str:
    parts = _EMPTY_BRACKETS.sub("", DIVISION.sub("", label)).split(",")
    return ", ".join(part for part in (p.strip(" -–—") for p in parts) if part) or label.strip()


def district(label: str) -> str:
    found = DIVISION.search(label)
    return f"{found.group(1).title()} {found.group(2)}" if found else ""


def words_in_common(a: str, b: str) -> float:
    mine, theirs = set(normal(a).split()), set(normal(b).split())
    return len(mine & theirs) / len(mine | theirs) if mine | theirs else 0.0
