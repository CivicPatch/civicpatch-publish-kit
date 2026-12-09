"""Runs a scenario's steps through receive and fold."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from humans import Claim, apply_claims, claims_from_checked
from model import Adapter, Policy, RawUpdate, Received, Roster, receive
from sweeps import settle


@dataclass(frozen=True)
class Send:
    raw: RawUpdate


@dataclass(frozen=True)
class SetPolicy:
    policy: Policy


@dataclass(frozen=True)
class SetAdapters:
    adapters: dict[str, Adapter]


@dataclass(frozen=True)
class Rollback:
    publisher: str
    id: str


@dataclass(frozen=True)
class ReplayFlagged:
    pass


@dataclass(frozen=True)
class Approve:
    """A civicpatch user approves an update that was held for an issue."""
    publisher: str
    id: str


Step = Send | SetPolicy | SetAdapters | Rollback | ReplayFlagged | Claim | Approve


@dataclass(frozen=True)
class Result:
    received: tuple[Received, ...]
    roster: Roster


def run(steps: Sequence[Step], policy: Policy, adapters: dict[str, Adapter]) -> Result:
    received: list[Received] = []
    claims: list[Claim] = []
    approved: set[tuple[str, str]] = set()
    for step in steps:
        if isinstance(step, Claim):
            claims.append(step)
        elif isinstance(step, Approve):
            approved.add((step.publisher, step.id))
        elif isinstance(step, Send):
            received.append(receive(step.raw, received, adapters, policy))
        elif isinstance(step, SetPolicy):
            policy = step.policy
        elif isinstance(step, SetAdapters):
            adapters = step.adapters
        elif isinstance(step, Rollback):
            received = [r for r in received if (r.raw.publisher, r.raw.id) != (step.publisher, step.id)]
        else:
            kept = [r for r in received if r.status != "flagged"]
            flagged = [r for r in received if r.status == "flagged"]
            for item in flagged:
                kept.append(receive(item.raw, kept, adapters, policy))
            received = kept
    checked = claims_from_checked([r.update for r in received if r.status == "accepted" and r.update])
    return Result(tuple(received), apply_claims(settle(received, policy, frozenset(approved)), claims + checked))


def with_verified(policy: Policy, *publishers: str) -> Policy:
    return replace(policy, verified=policy.verified | frozenset(publishers))
