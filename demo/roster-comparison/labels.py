"""Labels as compared. Pure.

No role vocabulary: two labels agree only when they are the same words, case, spacing and punctuation aside.
"""

import re

# A division named in label text: the comparison sets it aside to compare labels across places.
DIVISION = re.compile(r"\b(district|ward|precinct|subdistrict)\s*(\w+)", re.IGNORECASE)


def normal(label: str) -> str:
    """The label as compared: case, spacing and punctuation aside, every word counts, so a missing division is a
    difference."""
    return " ".join(re.sub(r"[^\w\s]", " ", label).casefold().split())


def without_division(label: str) -> str:
    """The label without its division: "council member" for "Council Member, District 3". What a publisher
    tracks is read from its own labels, never from a list of names."""
    return normal(DIVISION.sub(" ", label))
