"""What keeps the review queue current: open reviews that no longer matter are dismissed (plan step 9)."""

from collections.abc import Iterable
from dataclasses import replace

from model import Policy, Received, Roster, Update, fold

# The sweep's age limit, in the simulation's days; the app's is UNPUBLISHED_IMPORT_MAX_AGE.
MAX_AGE = 7
EXPIRED = "expired"
COVERED = "a newer review covers its posts"
NO_LONGER_APPLIES = "no longer applies"


def _posts(update: Update) -> set[tuple[str, str]]:
    return {(record.organization, label.lower()) for record in update.records for label in record.labels}


def _covered(update: Update, others: list[Update]) -> bool:
    newer = [other for other in others if other.seen_at > update.seen_at]
    posts = _posts(update)
    return bool(posts) and all(any(post in _posts(other) for other in newer) for post in posts)


def _content(roster: Roster) -> dict[str, dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]]]:
    """What a reader sees; credit for who said it first may move without anything changing."""
    return {organization: {key: (person.name, person.labels, person.emails) for key, person in members.items()}
            for organization, members in roster.people.items()}


def _reason(update: Update, held: list[Update], now: int, base: Roster, approving: Roster) -> str | None:
    if now - update.seen_at > MAX_AGE:
        return EXPIRED
    if _covered(update, [other for other in held if other is not update]):
        return COVERED
    if _content(approving) == _content(base):
        return NO_LONGER_APPLIES
    return None


def settle(received: Iterable[Received], policy: Policy, approved: frozenset[tuple[str, str]]) -> Roster:
    """The fold, then the sweep. A dismissed update stays unused; only its review goes."""
    received = list(received)
    base = fold(received, policy, approved)
    updates = [r.update for r in received if r.status == "accepted" and r.update]
    if not updates:
        return base
    now = max(update.seen_at for update in updates)
    held = [update for update in updates if update.id in base.held]
    dismissed: dict[str, str] = {}
    for update in held:
        approving = fold(received, policy, approved | {(update.publisher, update.id)})
        reason = _reason(update, held, now, base, approving)
        if reason is not None:
            dismissed[update.id] = reason
    reviews = tuple(line for line in base.reviews if not any(f" {i} from " in line for i in dismissed))
    return replace(base, reviews=reviews, dismissed=tuple(f"{i}: {r}" for i, r in sorted(dismissed.items())))
