"""The proposed publisher-update rules, as a model to test edge cases against.

A model of plans/archive/2026-12-05-publisher-updates.md, not the real fold: people match by
normalised name only, so matching scenarios show where the real matcher must be checked.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Literal

from identity import identified

Kind = Literal["whole", "changes"]
Status = Literal["accepted", "duplicate", "ignored", "flagged", "refused"]

SCRAPE = "civicpatch.org"
UNVERIFIED = 0
VERIFIED = 1


@dataclass(frozen=True)
class Record:
    name: str
    labels: tuple[str, ...]
    organization: str
    emails: tuple[str, ...] = ()
    end_date: str | None = None
    # Set by identity.identified: who the resolver says this is, so two people with one name stay apart.
    person: str = ""


@dataclass(frozen=True)
class Update:
    publisher: str
    id: str
    kind: Kind
    subject: str
    seen_at: int
    records: tuple[Record, ...]
    # Some records were set aside, so absences in this roster prove nothing.
    incomplete: bool = False
    # data.agent.type is human: a person entered or checked it, so it counts as a civicpatch user's edit.
    human: bool = False


@dataclass(frozen=True)
class RawUpdate:
    publisher: str
    id: str
    body: dict[str, object]
    received_at: int


@dataclass(frozen=True)
class Policy:
    verified: frozenset[str]
    organizations: frozenset[str]
    may_mark_human: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Received:
    raw: RawUpdate
    status: Status
    reason: str = ""
    update: Update | None = None
    set_aside: tuple[str, ...] = ()


@dataclass(frozen=True)
class Person:
    name: str
    labels: tuple[str, ...]
    emails: tuple[str, ...]
    decided_by: str
    emails_from: str = ""


@dataclass(frozen=True)
class Roster:
    people: dict[str, dict[str, Person]] = field(default_factory=dict[str, dict[str, Person]])
    reviews: tuple[str, ...] = ()
    held: tuple[str, ...] = ()
    dismissed: tuple[str, ...] = ()


Adapter = Callable[[RawUpdate], Update]


def person_key(name: str) -> str:
    return " ".join(name.lower().replace(".", "").split())


def who(record: Record) -> str:
    return record.person or person_key(record.name)


def trust_of(publisher: str, policy: Policy) -> int | None:
    if publisher in policy.verified:
        return VERIFIED
    if publisher == SCRAPE:
        return VERIFIED
    return None


def receive(
    raw: RawUpdate, seen: Iterable[Received], adapters: dict[str, Adapter], policy: Policy
) -> Received:
    earlier = [r for r in seen if r.raw.publisher == raw.publisher and r.raw.id == raw.id]
    if earlier and earlier[0].raw.body == raw.body:
        return Received(raw, "duplicate", "same publisher and id already received")
    if earlier:
        return Received(raw, "refused", "this id was used before for different content")
    if trust_of(raw.publisher, policy) is None:
        return Received(raw, "ignored", "publisher not on the verified list")
    try:
        update = adapters[raw.publisher](raw)
    except (KeyError, TypeError, ValueError) as error:
        return Received(raw, "flagged", f"adapter could not map it: {error!r}")
    if update.human and raw.publisher not in policy.may_mark_human:
        return Received(raw, "refused", "marked human, but this key may not send human updates")
    if update.kind == "whole" and update.subject not in policy.organizations:
        return Received(raw, "flagged", f"whole roster for unknown organization {update.subject!r}")
    update = replace(update, records=tuple(_place(r, seen) for r in update.records))
    placed = tuple(r for r in update.records if r.organization in policy.organizations)
    set_aside = tuple(f"{r.name}: unknown organization {r.organization or '(none)'!r}"
                      for r in update.records if r.organization not in policy.organizations)
    if update.records and not placed:
        return Received(raw, "flagged", "no record could be placed in an organization we know", set_aside=set_aside)
    # A seen date in the future counts as the moment we received it.
    update = replace(update, seen_at=min(update.seen_at, raw.received_at), records=placed,
                     incomplete=bool(set_aside))
    return Received(raw, "accepted", update=update, set_aside=set_aside)


def _place(record: Record, seen: Iterable[Received]) -> Record:
    """A record with no organization goes where we already hold that person in that office, if only one place."""
    if record.organization:
        return record
    wanted = {(person_key(record.name), label.lower()) for label in record.labels}
    places = {
        known.organization
        for r in seen if r.update
        for known in r.update.records
        if {(person_key(known.name), label.lower()) for label in known.labels} & wanted
    }
    return replace(record, organization=places.pop()) if len(places) == 1 else record


@dataclass(frozen=True)
class Statement:
    publisher: str
    trust: int
    seen_at: int
    present: bool
    record: Record | None
    source: str
    received: int = 0


def membership_key(name: str, label: str) -> str:
    return f"{person_key(name)} | {label.lower()}"


def memberships(update: Update) -> dict[str, Record]:
    """One entry per person in one office: a record with several labels is several memberships."""
    found: dict[str, Record] = {}
    for record in update.records:
        for label in record.labels:
            key = membership_key(who(record), label)
            before = found.get(key)
            # A second record for the same person and office adds its email, as a scrape's second page does.
            emails = record.emails if before is None else before.emails + tuple(e for e in record.emails if e not in before.emails)
            found[key] = replace(record, labels=(label,), emails=emails)
    return found


def _keys(update: Update) -> set[str]:
    return set(memberships(update))


def _reads_by_publisher(organization: str, updates: list[Update]) -> dict[str, list[Update]]:
    reads: dict[str, list[Update]] = {}
    for update in updates:
        if update.kind == "whole" and update.subject == organization:
            reads.setdefault(update.publisher, []).append(update)
    return {p: sorted(rs, key=lambda u: u.seen_at) for p, rs in reads.items()}


def _effective_reads(
    organization: str, updates: list[Update], approved: frozenset[tuple[str, str]]
) -> tuple[set[str], list[str]]:
    """Each publisher's newest read, unless it drops most of the people their previous read had."""
    held: set[str] = set()
    reviews: list[str] = []
    for publisher, reads in _reads_by_publisher(organization, updates).items():
        newest = reads[-1]
        if (publisher, newest.id) in approved:
            continue
        # The baseline is the read this publisher had sent before the newest arrived, not the next older by time.
        arrived = [read for read in updates if read in reads]
        earlier = arrived[: arrived.index(newest)]
        if earlier:
            before = _keys(earlier[-1])
            # A departure whose office someone else fills in the same roster is a replacement, not a drop.
            filled = {key.split(" | ", 1)[1] for key in _keys(newest)}
            dropped = {key for key in before - _keys(newest) if key.split(" | ", 1)[1] not in filled}
            if len(before) >= 2 and len(dropped) * 2 > len(before):
                reviews.append(f"organization roster {newest.id} from {publisher} drops {len(dropped)} of {len(before)} at once; held")
                held.add(newest.id)
    return held, reviews


def _listed_before(publisher: str, organization: str, key: str, seen_at: int, updates: list[Update]) -> bool:
    return any(
        u.publisher == publisher and u.seen_at < seen_at and key in _keys(u)
        and any(r.organization == organization for r in u.records)
        for u in updates
    )


def _rank(publisher: str, record: Record | None, policy: Policy) -> int:
    trust = trust_of(publisher, policy) or 0
    return trust


def _views(
    publisher: str, organization: str, key: str, updates: list[Update], held: set[str]
) -> list[tuple[int, bool, Record | None, str]]:
    """What one publisher said about one office, oldest first: present, absent, or nothing."""
    views: list[tuple[int, bool, Record | None, str]] = []
    for update in sorted((u for u in updates if u.publisher == publisher), key=lambda u: u.seen_at):
        if update.id in held:
            continue
        found = memberships(update).get(key)
        if found is not None and found.organization == organization:
            views.append((update.seen_at, True, found, f"{update.kind} {update.id}"))
        elif update.kind == "whole" and update.subject == organization and not update.incomplete \
                and _listed_before(publisher, organization, key, update.seen_at, updates):
            views.append((update.seen_at, False, None, f"whole {update.id}"))
    return views


def _statements_for(
    organization: str, key: str, updates: list[Update], held: set[str], policy: Policy
) -> list[Statement]:
    """Each publisher's current view of the office, dated when that view last changed."""
    statements: list[Statement] = []
    for publisher in sorted({u.publisher for u in updates}):
        views = _views(publisher, organization, key, updates, held)
        if not views:
            continue
        _, present, record, source = views[-1]
        changed_at = views[-1][0]
        for seen_at, was_present, _, _ in reversed(views):
            if was_present != present:
                break
            changed_at = seen_at
        latest_record = next((r for _, p, r, _ in reversed(views) if p and r), None)
        received = max(i for i, u in enumerate(updates) if u.publisher == publisher)
        statements.append(Statement(publisher, _rank(publisher, record or latest_record, policy), changed_at,
                                    present, record or latest_record, source, received))
    return statements


def _decide(statements: list[Statement]) -> Statement:
    # Two views that changed on the same day: the one we received later wins.
    return max(statements, key=lambda s: (s.trust, s.seen_at, s.received))


def source_words(statement: Statement) -> str:
    if statement.publisher == SCRAPE:
        return "civicpatch"
    return statement.publisher


def _emails(statements: list[Statement]) -> tuple[tuple[str, ...], str]:
    """From the highest-ranked, newest source that lists the person and gives emails."""
    with_emails = [s for s in statements if s.present and s.record and s.record.emails]
    if not with_emails:
        return (), ""
    best = max(with_emails, key=lambda s: (s.trust, s.seen_at))
    return (best.record.emails if best.record else ()), source_words(best)


def _issues(update: Update, people: set[str], holders: dict[tuple[str, str], str]) -> set[str]:
    """The review checks every automated changeset passes, ours included (plan step 9).

    A new post holds. A new person holds only when the post already has a holder who stays: a duplicate or a
    wrong person, not an election. A departure holds in `_effective_reads`, only when most of a roster goes.
    """
    found: set[str] = set()
    if not holders:
        return found
    listed = {who(r) for r in update.records}
    labels_now = {(who(r), r.organization, label.lower()) for r in update.records for label in r.labels}
    for record in update.records:
        person = who(record)
        for label in record.labels:
            post = (record.organization, label.lower())
            holder = holders.get(post)
            if holder is None:
                found.add("new post")
            elif person not in people and holder != person and (update.kind == "changes" or holder in listed):
                found.add("new person beside a holder who stays")
            # A roster that lists someone in a different post of the same organization, and no longer in their old one.
            if update.kind == "whole" and any(
                held_by == person and organization == record.organization and old != label.lower()
                and (person, organization, old) not in labels_now
                for (organization, old), held_by in holders.items()
            ):
                found.add("membership post changed")
    return found


def _held_for_issues(updates: list[Update], approved: frozenset[tuple[str, str]]) -> tuple[set[str], list[str]]:
    """Changesets with an issue wait for a civicpatch user; approved ones go through."""
    people: set[str] = set()
    holders: dict[tuple[str, str], str] = {}
    held: set[str] = set()
    lines: list[str] = []
    scrapes = [u.seen_at for u in updates if u.publisher == SCRAPE]
    # civicpatch's first collection to arrive has nothing to compare with; one run reads several organizations.
    first_run = scrapes[0] if scrapes else None
    latest_roster: dict[tuple[str, str], int] = {}
    held_by_feed: dict[tuple[str, str], list[str]] = {}
    for update in updates:
        feed = (update.publisher, update.subject)
        # Older than this publisher's latest roster here: that roster covers every office, so this can't win.
        if update.seen_at < latest_roster.get(feed, update.seen_at):
            continue
        if update.kind == "whole":
            latest_roster[feed] = update.seen_at
            # A newer roster dismisses this publisher's open holds here; a people change covers too little to.
            for superseded in held_by_feed.pop(feed, []):
                held.discard(superseded)
                lines = [line for line in lines if f" {superseded} from " not in line]
        first = update.publisher == SCRAPE and update.seen_at == first_run
        found: set[str] = set() if first or (update.publisher, update.id) in approved else _issues(update, people, holders)
        if found:
            held.add(update.id)
            held_by_feed.setdefault(feed, []).append(update.id)
            lines.append(f"{update.kind} {update.id} from {update.publisher}: {', '.join(sorted(found))}; held")
            continue
        for record in update.records:
            people.add(who(record))
            for label in record.labels:
                holders[(record.organization, label.lower())] = who(record)
    return held, lines


def fold(received: Iterable[Received], policy: Policy, approved: frozenset[tuple[str, str]] = frozenset()) -> Roster:
    updates = [r.update for r in received if r.status == "accepted" and r.update]
    updates = [u for u in updates if trust_of(u.publisher, policy) is not None]
    # A human update is a civicpatch user's edit (humans.claims_from_checked), never reviewed.
    updates = identified([u for u in updates if not u.human])
    held_for_issues, issue_lines = _held_for_issues(updates, approved)
    organizations = {u.subject for u in updates if u.kind == "whole"}
    organizations |= {rec.organization for u in updates for rec in u.records}
    people: dict[str, dict[str, Person]] = {}
    reviews: list[str] = list(issue_lines)
    all_held: set[str] = set(held_for_issues)
    for organization in sorted(organizations):
        held, held_lines = _effective_reads(organization, updates, approved)
        all_held |= held
        held |= held_for_issues
        reviews.extend(f"{organization}: {line}" for line in held_lines)
        keys = {k for u in updates for k, rec in memberships(u).items() if rec.organization == organization}
        members: dict[str, Person] = {}
        for key in sorted(keys):
            statements = _statements_for(organization, key, updates, held, policy)
            if not statements:
                continue
            winner = _decide(statements)
            if winner.present and winner.record:
                emails, emails_from = _emails(statements)
                members[key] = Person(winner.record.name, winner.record.labels, emails, source_words(winner),
                                      emails_from)
        people[organization] = members
    return Roster(people, tuple(reviews), tuple(sorted(all_held)))
