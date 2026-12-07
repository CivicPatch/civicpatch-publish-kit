"""Prints each scenario: what a person wants, what the rules do, and whether they match."""

from engine import Result
from scenarios import COUNCIL, results


def describe(result: Result) -> str:
    people = result.roster.people.get(COUNCIL, {})
    roster = ", ".join(
        f"{p.name} [{' + '.join(p.labels)}]" + (f" <{' '.join(p.emails)}>" if p.emails else "")
        for p in people.values()
    )
    received = ", ".join(f"{r.raw.id}:{r.status}" for r in result.received)
    reviews = "; ".join(result.roster.reviews) or "none"
    return f"roster: {roster or '(empty)'}\n    received: {received}\n    reviews: {reviews}"


def main() -> None:
    rows = results()
    for scenario, result, ok in rows:
        print(f"{'SUCCESS' if ok else 'FAILURE'} {scenario.title}")
        print(f"    wanted: {scenario.desired}")
        print(f"    {describe(result)}")
    issues = sum(1 for _, _, ok in rows if not ok)
    print(f"\n{len(rows) - issues} success, {issues} failure")


if __name__ == "__main__":
    main()
