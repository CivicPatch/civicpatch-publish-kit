"""The fold's rules as properties, tried on random sequences of updates.

Run: mise run check (from the repo root)
"""

import random
import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).parent))

from adapters import ADAPTERS_V1
from engine import Approve, Send, Step, run
from humans import Claim
from model import SCRAPE
from scenarios import CHANGES, COUNCIL, EMPOWERED, WHOLE, event, scenario_policy
from sweeps import MAX_AGE

NAMES = ["Jane Doe", "Bob Ray", "Mia Lee", "Sam Kim"]
LABELS = ["Council Member, District 1", "Council Member, District 2", "Council Member, District 3", "Mayor"]
PUBLISHERS = [SCRAPE, EMPOWERED, "other.example"]
POLICY = scenario_policy(None)  # type: ignore[arg-type]

# What hypothesis draws: who holds which office, and one update as (publisher, kind, holdings).
Held = list[tuple[str, str]]
Drawn = tuple[str, str, Held]

holdings = st.lists(st.tuples(st.sampled_from(NAMES), st.sampled_from(LABELS)), unique=True, max_size=4)
update = st.tuples(st.sampled_from(PUBLISHERS), st.sampled_from([WHOLE, CHANGES]), holdings)


def _send(number: int, publisher: str, kind: str, held: Held, time: int) -> Send:
    records = [{"name": name, "label": label, "organization_label": COUNCIL} for name, label in held]
    return event(publisher, f"u{number}", kind, time, *records)


def _steps(updates: list[Drawn], times: list[int], approve: bool) -> list[Step]:
    """Each update sent at its own time; approved straight away when approve, so review holds stay out."""
    steps: list[Step] = []
    for number, ((publisher, kind, held), time) in enumerate(zip(updates, times)):
        sent = _send(number, publisher, kind, held, time)
        steps.append(sent)
        if approve:
            steps.append(Approve(publisher, sent.raw.id))
    return steps


def roster(steps: list[Step]) -> frozenset[tuple[str, str]]:
    people = run(steps, POLICY, ADAPTERS_V1).roster.people.get(COUNCIL, {})
    return frozenset((person.name, person.labels[0]) for person in people.values())


sequences = st.lists(update, min_size=1, max_size=6)


def _times(count: int) -> list[int]:
    return list(range(1, count + 1))


@settings(max_examples=300, deadline=None)
@given(sequences, st.randoms())
def test_arrival_order_does_not_matter_when_times_differ(updates: list[Drawn], rng: random.Random) -> None:
    steps = _steps(updates, _times(len(updates)), approve=True)
    pairs = [steps[i:i + 2] for i in range(0, len(steps), 2)]
    rng.shuffle(pairs)
    shuffled = [step for pair in pairs for step in pair]
    assert roster(shuffled) == roster(steps)


def reviews(steps: list[Step]) -> tuple[str, ...]:
    return run(steps, POLICY, ADAPTERS_V1).roster.reviews


@settings(max_examples=300, deadline=None)
@given(sequences, st.randoms())
def test_each_publisher_has_at_most_one_held_roster_per_organization(updates: list[Drawn], rng: random.Random) -> None:
    steps = _steps(updates, _times(len(updates)), approve=False)
    rng.shuffle(steps)
    # People changes may stack until a roster comes; a roster dismisses them and any older roster.
    held = [line.split(" from ")[1].split(":")[0] for line in reviews(steps)
            if line.startswith("whole ") and line.endswith("; held")]
    assert len(held) == len(set(held))


@settings(max_examples=300, deadline=None)
@given(sequences, st.sampled_from(PUBLISHERS), st.sampled_from([WHOLE, CHANGES]), holdings)
def test_an_outdated_update_is_never_itself_held(updates: list[Drawn], publisher: str, kind: str, held: Held) -> None:
    steps = _steps(updates, [t + 1 for t in _times(len(updates))], approve=False)
    if not any(p == publisher and k == WHOLE for p, k, _ in updates):
        return
    # Time 1 is older than this publisher's roster, so it is never checked. It can still change which other
    # reviews matter: a roster it proves the publisher tracked makes a later omission count.
    old = _send(99, publisher, kind, held, 1)
    assert not any(" u99 from " in line for line in reviews(steps + [old]))


@settings(max_examples=300, deadline=None)
@given(sequences, st.integers(min_value=0, max_value=5))
def test_sending_the_same_data_again_changes_nothing(updates: list[Drawn], pick: int) -> None:
    steps = _steps(updates, _times(len(updates)), approve=True)
    publisher, kind, held = updates[pick % len(updates)]
    again = _send(99, publisher, kind, held, len(updates) + 1)
    # Only a resend of that publisher's latest view of every office counts as "the same data".
    latest_of_publisher = [u for u in updates if u[0] == publisher][-1]
    if latest_of_publisher != (publisher, kind, held):
        return
    assert roster(steps + [again, Approve(publisher, "u99")]) == roster(steps)


@settings(max_examples=300, deadline=None)
@given(sequences, st.sampled_from(PUBLISHERS), holdings)
def test_a_people_change_never_removes_anyone(updates: list[Drawn], publisher: str, held: Held) -> None:
    steps = _steps(updates, _times(len(updates)), approve=True)
    change = _send(99, publisher, CHANGES, held, len(updates) + 1)
    assert roster(steps) <= roster(steps + [change, Approve(publisher, "u99")])


@settings(max_examples=300, deadline=None)
@given(sequences, st.sampled_from(PUBLISHERS), holdings)
def test_a_roster_removes_only_what_that_publisher_listed_before(updates: list[Drawn], publisher: str, held: Held) -> None:
    steps = _steps(updates, _times(len(updates)), approve=True)
    whole = _send(99, publisher, WHOLE, held, len(updates) + 1)
    removed = roster(steps) - roster(steps + [whole, Approve(publisher, "u99")])
    # "Listed" means in any of that publisher's updates, roster or people change.
    listed_before = {pair for p, _, h in updates if p == publisher for pair in h}
    assert removed <= listed_before


@settings(max_examples=300, deadline=None)
@given(sequences, st.sampled_from(NAMES), st.sampled_from(LABELS), st.booleans())
def test_a_civicpatch_users_edit_always_wins(updates: list[Drawn], name: str, label: str, accept: bool) -> None:
    claim = Claim("accept" if accept else "reject", COUNCIL, name, label, 0)
    steps = [claim] + _steps(updates, _times(len(updates)), approve=True)
    assert ((name, label) in roster(steps)) == accept


def _open_reviews(steps: list[Step]) -> list[str]:
    result = run(steps, POLICY, ADAPTERS_V1).roster
    dismissed = {line.split(":")[0] for line in result.dismissed}
    return [update_id for update_id in result.held if update_id not in dismissed]


def _content(steps: list[Step]) -> frozenset[tuple[str, str, tuple[str, ...]]]:
    people = run(steps, POLICY, ADAPTERS_V1).roster.people.get(COUNCIL, {})
    return frozenset((p.name, p.labels[0], p.emails) for p in people.values())


@settings(max_examples=200, deadline=None)
@given(sequences)
def test_every_open_review_would_change_the_roster(updates: list[Drawn]) -> None:
    steps = _steps(updates, _times(len(updates)), approve=False)
    sent = {step.raw.id: step.raw.publisher for step in steps if isinstance(step, Send)}
    for update_id in _open_reviews(steps):
        assert _content(steps + [Approve(sent[update_id], update_id)]) != _content(steps)


@settings(max_examples=200, deadline=None)
@given(sequences, st.integers(min_value=1, max_value=20))
def test_no_open_review_outlives_the_age_limit(updates: list[Drawn], gap: int) -> None:
    times = [1 + i * gap for i in range(len(updates))]
    steps = _steps(updates, times, approve=False)
    time_of = {step.raw.id: int(str(step.raw.body["time"])) for step in steps if isinstance(step, Send)}
    for update_id in _open_reviews(steps):
        assert max(times) - time_of[update_id] <= MAX_AGE


@settings(max_examples=200, deadline=None)
@given(sequences)
def test_an_older_review_never_stays_beside_newer_ones_about_all_its_posts(updates: list[Drawn]) -> None:
    steps = _steps(updates, _times(len(updates)), approve=False)
    posts = {f"u{n}": {(COUNCIL, label.lower()) for _, label in held} for n, (_, _, held) in enumerate(updates)}
    time_of = {f"u{n}": n + 1 for n in range(len(updates))}
    still = _open_reviews(steps)
    for update_id in still:
        newer = [other for other in still if time_of[other] > time_of[update_id]]
        covered = posts[update_id] and all(any(p in posts[o] for o in newer) for p in posts[update_id])
        assert not covered


@settings(max_examples=200, deadline=None)
@given(sequences, holdings, st.sampled_from([WHOLE, CHANGES]))
def test_a_person_checked_update_beats_every_bot_update_and_is_never_held(updates: list[Drawn], held: Held, kind: str) -> None:
    steps = _steps(updates, [t + 1 for t in _times(len(updates))], approve=False)
    records = [{"name": name, "label": label, "organization_label": COUNCIL} for name, label in held]
    # Time 1 is older than every bot update here, and it still wins.
    checked = event(EMPOWERED, "h1", kind, 1, *records, agent={"type": "human", "id": "staff-42"})
    result = run(steps + [checked], POLICY, ADAPTERS_V1).roster
    assert set(held) <= roster(steps + [checked])
    assert not any(" h1 from " in line for line in result.reviews)
