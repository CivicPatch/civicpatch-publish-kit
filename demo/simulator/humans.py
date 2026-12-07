"""Edits made by people in our app, applied over the publishers' fold."""

from dataclasses import dataclass, replace
from typing import Literal

from model import Person, Roster, Update, membership_key

ClaimKind = Literal["accept", "reject"]


@dataclass(frozen=True)
class Claim:
    kind: ClaimKind
    organization: str
    name: str
    label: str
    day: int


def apply_claims(roster: Roster, claims: list[Claim]) -> Roster:
    """A human edit outranks every publisher and stands until undone; the latest edit to an office wins."""
    people = {org: dict(members) for org, members in roster.people.items()}
    for claim in sorted(claims, key=lambda c: c.day):
        key = membership_key(claim.name, claim.label)
        members = people.setdefault(claim.organization, {})
        if claim.kind == "reject":
            members.pop(key, None)
            continue
        kept = members.get(key)
        emails, emails_from = (kept.emails, kept.emails_from) if kept else ((), "")
        members[key] = Person(claim.name, (claim.label,), emails, "civicpatch user", emails_from)
    return replace(roster, people=people)


def claims_from_checked(updates: list[Update]) -> list[Claim]:
    """A human update as a civicpatch user's edits: each record accepted; a roster also rejects what that
    publisher listed before and leaves out now, and any other post of a person it lists."""
    claims: list[Claim] = []
    for update in updates:
        if not update.human:
            continue
        listed = {(r.organization, r.name, label) for r in update.records for label in r.labels}
        claims += [Claim("accept", o, n, label, update.seen_at) for o, n, label in sorted(listed)]
        if update.kind != "whole":
            continue
        before = {(r.organization, r.name, label) for u in updates
                  if u.publisher == update.publisher and u.seen_at < update.seen_at
                  for r in u.records for label in r.labels if r.organization == update.subject}
        # A person this roster lists holds only the posts it lists for them here: their other posts end.
        named = {name for _, name, _ in listed}
        before |= {(r.organization, r.name, label) for u in updates for r in u.records for label in r.labels
                   if r.organization == update.subject and r.name in named}
        claims += [Claim("reject", o, n, label, update.seen_at) for o, n, label in sorted(before - listed)]
    return claims
