"""Edge cases: what a person would want, against what the proposed rules do."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from adapters import ADAPTERS_FIXED, ADAPTERS_V1, DATASCHEMA_V1, EMPOWERED, ORGANIZATION_ROSTER, PEOPLE_CHANGES
from engine import Approve, ReplayFlagged, Result, Rollback, Send, SetAdapters, SetPolicy, Step, run, with_verified
from humans import Claim
from model import SCRAPE, Policy, RawUpdate

COUNCIL = "council"
WHOLE = ORGANIZATION_ROSTER
CHANGES = PEOPLE_CHANGES
PARKS = "parks-board"
MAYOR_OFFICE = "mayor-office"
OTHER = "other.example"
# A made-up verified publisher for the cases where a publisher gets it wrong.
BAD_ACTOR = "z.example"
POLICY = Policy(verified=frozenset({EMPOWERED, OTHER}), organizations=frozenset({COUNCIL, PARKS, MAYOR_OFFICE}),
                may_mark_human=frozenset({EMPOWERED, OTHER}))
PERSON = {"type": "human", "id": "staff-42"}

JANE = {"name": "Jane Doe", "label": "Council Member, District 1", "organization_label": COUNCIL}
BOB = {"name": "Bob Ray", "label": "Council Member, District 2", "organization_label": COUNCIL}
MIA = {"name": "Mia Lee", "label": "Mayor", "organization_label": COUNCIL}
NAMES_7 = [f"P{i} Person" for i in range(1, 8)]
SEVEN = [{"name": n, "label": f"Seat {i}", "organization_label": COUNCIL} for i, n in enumerate(NAMES_7, 1)]
SIX = SEVEN[:6]
PAT = {"name": "Pat Ng", "label": "Commissioner", "organization_label": PARKS}
SAM = {"name": "Sam Kim", "label": "Council Member, District 3", "organization_label": COUNCIL}


def posts(result: Result) -> set[tuple[str, str]]:
    return {(p.name, p.labels[0]) for p in result.roster.people.get(COUNCIL, {}).values()}


def event(
    publisher: str, id: str, kind: str, time: int, *records: Mapping[str, object],
    subject: str = COUNCIL, received_at: int | None = None, agent: Mapping[str, object] | None = None,
    dataschema: str | None = DATASCHEMA_V1,
) -> Send:
    data: dict[str, object] = {"records": [dict(record) for record in records]}
    if agent:
        data["agent"] = dict(agent)
    body: dict[str, object] = {"type": kind, "subject": subject, "time": str(time), "data": data}
    if dataschema is not None:
        body["dataschema"] = dataschema
    return Send(RawUpdate(publisher, id, body, time if received_at is None else received_at))


def scrape(id: str, time: int, *records: Mapping[str, object]) -> Send:
    return event(SCRAPE, id, WHOLE, time, *records)


X_Y_BASE: list[Step] = [event("x.example", "x1", WHOLE, 10, *SIX), event("y.example", "y1", WHOLE, 11, *SEVEN),
                        Approve("y.example", "y1")]


BASE: list[Step] = [scrape("s1", 10, JANE, BOB, MIA)]

PARTNERS = [f"p{i}.example" for i in range(1, 7)]
NOTICED = dict(zip(PARTNERS, [20, 22, 25, 30, 40, 60]))
SIX_PARTNERS: list[Step] = list(BASE) + [event(p, f"{p}-10", WHOLE, 10, JANE, BOB, MIA) for p in PARTNERS] + [
    event(p, f"{p}-{day}", WHOLE, day, *((JANE, MIA) if day >= NOTICED[p] else (JANE, BOB, MIA)))
    for day in range(14, 61, 7) for p in PARTNERS if day < NOTICED[p]
] + [event(p, f"{p}-{NOTICED[p]}", WHOLE, NOTICED[p], JANE, MIA) for p in PARTNERS]



@dataclass(frozen=True)
class Scenario:
    title: str
    desired: str
    steps: Sequence[Step]
    check: Callable[[Result], bool]


def names(result: Result) -> set[str]:
    return {p.name for p in result.roster.people.get(COUNCIL, {}).values()}


def statuses(result: Result) -> list[str]:
    return [r.status for r in result.received]


def emails_of(result: Result, name: str) -> tuple[str, ...]:
    people = result.roster.people.get(COUNCIL, {})
    return next((p.emails for p in people.values() if p.name == name), ())


_CORE: list[Scenario] = [
    Scenario("Scrape alone", "Jane, Bob and Mia on the roster", BASE,
             lambda r: names(r) == {"Jane Doe", "Bob Ray", "Mia Lee"}),
    Scenario("Verified whole roster agrees", "No change, no review",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB, MIA)],
             lambda r: names(r) == {"Jane Doe", "Bob Ray", "Mia Lee"} and not r.roster.reviews),
    Scenario("Verified whole roster adds a person", "Held as a new person; Sam joins once a user approves",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB, MIA, SAM), Approve(EMPOWERED, "e1")],
             lambda r: "Sam Kim" in names(r)),
    Scenario("Verified whole roster omits Bob", "Bob leaves",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA), event(EMPOWERED, "e1", WHOLE, 12, JANE, MIA)],
             lambda r: "Bob Ray" not in names(r)),
    Scenario("Later scrape still lists Bob after verified said he left", "Bob stays gone; the verified publisher changed its view most recently",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA), event(EMPOWERED, "e1", WHOLE, 12, JANE, MIA),
                     scrape("s2", 20, JANE, BOB, MIA)],
             lambda r: "Bob Ray" not in names(r) and not r.roster.reviews),
    Scenario("Change adds an email to Jane only", "Jane gains it; nobody else is touched",
             BASE + [event(EMPOWERED, "e1", CHANGES, 12, {**JANE, "email": "jane@city.gov"})],
             lambda r: emails_of(r, "Jane Doe") == ("jane@city.gov",) and names(r) == {"Jane Doe", "Bob Ray", "Mia Lee"}),
    Scenario("Change ends Bob's term", "Bob stays; only a full roster can remove him",
             BASE + [event(EMPOWERED, "e1", CHANGES, 12, {**BOB, "end_date": "2026-11-30"})],
             lambda r: names(r) == {"Jane Doe", "Bob Ray", "Mia Lee"}),
    Scenario("Older update arrives after a newer one", "The newer one holds",
             BASE + [event(EMPOWERED, "e2", WHOLE, 15, JANE, MIA), event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB, MIA)],
             lambda r: "Bob Ray" not in names(r)),
    Scenario("Same update sent twice", "The second is ignored as a duplicate",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB, MIA)] * 2,
             lambda r: statuses(r).count("duplicate") == 1),
    Scenario("An id reused for different content", "Refused; Bob stays",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB, MIA), event(EMPOWERED, "e1", WHOLE, 13, JANE, MIA)],
             lambda r: "refused" in statuses(r) and "Bob Ray" in names(r)),
    Scenario("An update without a dataschema", "Held, roster unchanged",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, dataschema=None)],
             lambda r: "flagged" in statuses(r) and len(names(r)) == 3),
    Scenario("Whole roster for an organization we can't match", "Kept and flagged, roster unchanged",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, subject="zoning-board")],
             lambda r: "flagged" in statuses(r) and len(names(r)) == 3),
    Scenario("Publisher renames `name` to `full_name`, then the adapter is fixed and replayed", "Flagged first, applied after replay",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, {**{k: v for k, v in SAM.items() if k != "name"}, "full_name": "Sam Kim"}, JANE, BOB, MIA),
                     SetAdapters(ADAPTERS_FIXED), ReplayFlagged(), Approve(EMPOWERED, "e1")],
             lambda r: "Sam Kim" in names(r) and "flagged" not in statuses(r)),
    Scenario("Name variant: 'Jane A. Doe' in a verified whole roster", "Same person as Jane Doe, her history kept",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, {**JANE, "name": "Jane A. Doe"}, BOB, MIA)],
             lambda r: names(r) == {"Jane Doe", "Bob Ray", "Mia Lee"}),
    Scenario("Verified 'whole' roster covers the council but not the mayor", "Mia stays: they just don't cover her",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB)],
             lambda r: "Mia Lee" in names(r)),
    Scenario("Verified whole roster is empty (a publisher bug)", "Held for review, not applied",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA), event(EMPOWERED, "e1", WHOLE, 12)],
             lambda r: len(names(r)) == 3 and bool(r.roster.reviews)),
    Scenario("Two verified publishers disagree, each sending in turn", "Bob comes back: z.example\'s first roster is newer than other.example dropping him, and nothing notices",
             BASE + [event(OTHER, "o0", WHOLE, 11, JANE, BOB, MIA), event(OTHER, "o1", WHOLE, 12, JANE, MIA),
                     event(BAD_ACTOR, "b1", WHOLE, 13, JANE, BOB, MIA)],
             lambda r: "Bob Ray" in names(r) and not r.roster.reviews),
    Scenario("Change adds a person no roster has listed", "Held as a new person; Sam joins once a user approves",
             BASE + [event(EMPOWERED, "e1", CHANGES, 12, SAM), Approve(EMPOWERED, "e1")],
             lambda r: "Sam Kim" in names(r)),
    Scenario("Email replaced by a change while the page still prints the old one", "Only the new email",
             [scrape("s1", 10, {**JANE, "email": "old@city.gov"}, BOB, MIA),
              event(EMPOWERED, "e1", CHANGES, 12, {**JANE, "email": "new@city.gov"})],
             lambda r: emails_of(r, "Jane Doe") == ("new@city.gov",)),
    Scenario("Rolling back a bad verified update", "Roster returns to the scrape's",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA), event(EMPOWERED, "e1", WHOLE, 12, JANE, MIA),
                     Rollback(EMPOWERED, "e1")],
             lambda r: len(names(r)) == 3),
    Scenario("Publisher removed from the verified list", "Their updates stop counting",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA), event(EMPOWERED, "e1", WHOLE, 12, JANE, MIA),
                     SetPolicy(Policy(frozenset(), frozenset({COUNCIL})))],
             lambda r: len(names(r)) == 3),
    Scenario("Change older than the same publisher's whole roster", "The roster supersedes it",
             BASE + [event(EMPOWERED, "e2", WHOLE, 15, {**JANE, "email": "new@city.gov"}, BOB, MIA),
                     event(EMPOWERED, "e1", CHANGES, 12, {**JANE, "email": "old@city.gov"})],
             lambda r: emails_of(r, "Jane Doe") == ("new@city.gov",)),
    Scenario("Seen date far in the future", "Treated as now, so later updates still win",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA),
                     event(EMPOWERED, "e1", WHOLE, 99_999, JANE, MIA, received_at=13),
                     event(EMPOWERED, "e2", WHOLE, 20, JANE, BOB, MIA)],
             lambda r: "Bob Ray" in names(r)),
    Scenario("One person, two offices, sent as two records", "One person holding both",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB, MIA, {**MIA, "label": "Council Member, At Large"}),
                     Approve(EMPOWERED, "e1")],
             lambda r: sum(1 for p in r.roster.people[COUNCIL].values() if p.name == "Mia Lee") == 2),
    Scenario("Same seen date, same trust, disagreeing", "Both views date from day 12, so the one we received later wins: Bob stays",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA), event(EMPOWERED, "e1", WHOLE, 12, JANE, MIA),
                     event("other.example", "o1", WHOLE, 12, JANE, BOB, MIA)],
             lambda r: "Bob Ray" in names(r) and not r.roster.reviews),
    Scenario("Stale data re-sent with today's date brings back someone who left", "Bob comes back: re-sending him is a change of view, and nothing notices",
             BASE + [event(BAD_ACTOR, "b0", WHOLE, 11, JANE, BOB, MIA),
                     event(BAD_ACTOR, "b1", WHOLE, 15, JANE, MIA),
                     event(BAD_ACTOR, "b2", WHOLE, 25, JANE, BOB, MIA)],
             lambda r: "Bob Ray" in names(r) and not r.roster.reviews),
    Scenario("Publisher X tracks 6 offices, Y tracks 7: Y's seventh is kept", "All 7 kept; X's roster never ends the 7th",
             X_Y_BASE + [event("x.example", "x2", WHOLE, 20, *SIX)],
             lambda r: names(r) == set(NAMES_7)),
    Scenario("Y reports the seventh office's holder left", "The seventh leaves; the other 6 stay",
             X_Y_BASE + [event("y.example", "y2", WHOLE, 20, *SIX)],
             lambda r: names(r) == set(NAMES_7[:6])),
    Scenario("X drops someone Y still lists", "X dropped P1 most recently, so P1 leaves",
             X_Y_BASE + [event("x.example", "x2", WHOLE, 20, *SIX[1:]), event("y.example", "y2", WHOLE, 21, *SEVEN)],
             lambda r: names(r) == set(NAMES_7[1:]) and not r.roster.reviews),
    Scenario("A record names no organization", "That record waits for a person; the rest are used; nobody leaves",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA),
                     event(EMPOWERED, "e1", WHOLE, 12, JANE, MIA, {**SAM, "organization_label": None})],
             lambda r: names(r) == {"Jane Doe", "Bob Ray", "Mia Lee"} and any(x.set_aside for x in r.received)),
    Scenario("A publisher names the council differently", "Those records wait for a person; nobody is duplicated or removed",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA),
                     event(EMPOWERED, "e1", WHOLE, 12, JANE, MIA, {**BOB, "organization_label": "City Council"})],
             lambda r: names(r) == {"Jane Doe", "Bob Ray", "Mia Lee"} and any(x.set_aside for x in r.received)),
    Scenario("A publisher's roster leaves out a whole organization we have", "The parks board stays as it is",
             [scrape("s1", 10, JANE, BOB, MIA), event(SCRAPE, "s2", WHOLE, 10, PAT, subject=PARKS),
              event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB, MIA)],
             lambda r: {p.name for p in r.roster.people.get(PARKS, {}).values()} == {"Pat Ng"}),
    Scenario("A publisher places the mayor in a different organization than we do", "Held as a new post for a user to decide",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, {**MIA, "organization_label": MAYOR_OFFICE}, subject=MAYOR_OFFICE)],
             lambda r: any("new post" in x for x in r.roster.reviews) and "Mia Lee" in names(r)),
    Scenario("A record names no organization, but we already hold that person in that office", "Placed where we have them",
             BASE + [event(EMPOWERED, "e1", CHANGES, 12, {**JANE, "organization_label": None, "email": "jane@city.gov"})],
             lambda r: emails_of(r, "Jane Doe") == ("jane@city.gov",) and not any(x.set_aside for x in r.received)),
    Scenario("A second verified partner adds someone", "Both partners count; the new person is added",
             BASE + [event(EMPOWERED, "e1", WHOLE, 11, JANE, BOB, MIA), event(OTHER, "o1", CHANGES, 12, SAM),
                     Approve(OTHER, "o1")],
             lambda r: names(r) == {"Jane Doe", "Bob Ray", "Mia Lee", "Sam Kim"}),
    Scenario("A civicpatch user adds someone no publisher lists", "They stay, through later rosters",
             BASE + [Claim("accept", COUNCIL, "Sam Kim", SAM["label"], 11),
                     event(EMPOWERED, "e1", WHOLE, 12, JANE, BOB, MIA), scrape("s2", 13, JANE, BOB, MIA)],
             lambda r: "Sam Kim" in names(r) and not r.roster.reviews),
    Scenario("A verified partner later drops someone a civicpatch user added", "The edit stands; a user edit outranks every publisher",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA, SAM), Approve(EMPOWERED, "e0"),
                     Claim("accept", COUNCIL, "Sam Kim", SAM["label"], 11),
                     event(EMPOWERED, "e1", WHOLE, 14, JANE, BOB, MIA)],
             lambda r: "Sam Kim" in names(r) and not r.roster.reviews),
    Scenario("A civicpatch user removes Bob, then the next roster still lists him", "Bob stays removed: a user edit outranks civicpatch",
             BASE + [Claim("reject", COUNCIL, "Bob Ray", BOB["label"], 11), scrape("s2", 14, JANE, BOB, MIA)],
             lambda r: "Bob Ray" not in names(r)),
    Scenario("A civicpatch user removes Bob and nothing newer arrives", "Bob stays removed",
             BASE + [Claim("reject", COUNCIL, "Bob Ray", BOB["label"], 11)],
             lambda r: "Bob Ray" not in names(r)),
    Scenario("Six verified partners notice Bob leaving at different times", "Bob leaves on day 20 and stays gone, though slow partners keep re-sending him",
             SIX_PARTNERS,
             lambda r: "Bob Ray" not in names(r) and not r.roster.reviews),
    Scenario("A partner lists Bob again after he left", "Bob comes back, with no review",
             SIX_PARTNERS + [event("p1.example", "p1-70", WHOLE, 70, JANE, BOB, MIA)],
             lambda r: "Bob Ray" in names(r)),
]

_MORE_1: list[Scenario] = [
    Scenario("civicpatch drops Bob after a partner still lists him", "Bob leaves: civicpatch changed its view last",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA), scrape("s2", 20, JANE, MIA)],
             lambda r: "Bob Ray" not in names(r)),
    Scenario("A people change with no email keeps the email we have", "Jane keeps her email",
             [scrape("s1", 10, {**JANE, "email": "jane@city.gov"}, BOB, MIA),
              event(EMPOWERED, "e1", CHANGES, 12, {**JANE, "phone": "206-555-0100"})],
             lambda r: emails_of(r, "Jane Doe") == ("jane@city.gov",)),
]

FAKES = [{"name": f"Fake Person {i}", "label": f"Council Member, District {i + 10}", "organization_label": COUNCIL}
         for i in range(1, 21)]


# The last step is the fix: the table's Before column shows the weakness, After shows it put right.
_MORE_2: list[Scenario] = [
    Scenario("A roster swaps two council members' districts", "Held as a changed membership post for a user to check",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA),
                     event(EMPOWERED, "e1", WHOLE, 12, {**JANE, "label": BOB["label"]}, {**BOB, "label": JANE["label"]}, MIA)],
             lambda r: any("membership post changed" in x for x in r.roster.reviews)
             and {(p.name, p.labels[0]) for p in r.roster.people[COUNCIL].values()} >= {("Jane Doe", JANE["label"])}),
    Scenario("A roster lists a second person in Jane's post while she stays", "Held as a new person beside a holder who stays",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE, {**SAM, "label": JANE["label"]}, BOB, MIA)],
             lambda r: any("new person beside" in x for x in r.roster.reviews) and "Sam Kim" not in names(r)),
    Scenario("A publisher corrects an email it got wrong", "The later, corrected email is used",
             BASE + [event(EMPOWERED, "e1", CHANGES, 12, {**JANE, "email": "jane.doe@seatle.gov"}),
                     event(EMPOWERED, "e2", CHANGES, 13, {**JANE, "email": "jane.doe@seattle.gov"})],
             lambda r: [p.emails for p in r.roster.people[COUNCIL].values() if p.name == "Jane Doe"] == [("jane.doe@seattle.gov",)]),
    Scenario("A stolen key adds twenty made-up people", "Held: none of the twenty posts exist",
             BASE + [event(BAD_ACTOR, "b1", CHANGES, 12, *FAKES)],
             lambda r: len(names(r)) == 3 and any("new post" in x for x in r.roster.reviews)),
]

JANE_D3 = {**JANE, "label": SAM["label"]}

# The review queue stays current (plan, open question on arrival order: proposals 1 to 3).
_MORE_3: list[Scenario] = [
    Scenario("A review closes once newer data settles its post", "Dismissed: approving it would change nothing",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE_D3, BOB, MIA), scrape("s2", 13, JANE_D3, BOB, MIA),
                     Approve(SCRAPE, "s2")],
             lambda r: not r.roster.reviews and "e1: no longer applies" in r.roster.dismissed),
    Scenario("A people change about Bob leaves the review about Jane open", "Still held: the change says nothing about Jane's post",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE_D3, BOB, MIA),
                     event(OTHER, "o1", CHANGES, 13, {**BOB, "email": "bob.ray@seattle.gov"})],
             lambda r: any(" e1 from " in x for x in r.roster.reviews) and not r.roster.dismissed),
    Scenario("A review nobody answers expires after 7 days", "Dismissed as expired; the publisher's next send raises it again",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE_D3, BOB, MIA), event(SCRAPE, "s2", WHOLE, 20, PAT, subject=PARKS),
                     Approve(SCRAPE, "s2")],
             lambda r: not r.roster.reviews and "e1: expired" in r.roster.dismissed),
    Scenario("Two publishers' reviews of the same post", "The newer one stays; the older is dismissed",
             BASE + [event(EMPOWERED, "e1", CHANGES, 12, JANE_D3), event(OTHER, "o1", CHANGES, 13, SAM)],
             lambda r: [x for x in r.roster.reviews if " e1 from " in x] == []
             and any(" o1 from " in x for x in r.roster.reviews) and "e1: a newer review covers its posts" in r.roster.dismissed),
]

_MORE_4: list[Scenario] = [
    Scenario("A person-checked roster moves Jane", "Used at once, as a civicpatch user's edit; no review",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE_D3, BOB, MIA, agent=PERSON)],
             lambda r: not r.roster.reviews and ("Jane Doe", JANE_D3["label"]) in posts(r)),
    Scenario("A person-checked update from a key without permission", "Refused",
             BASE + [event(BAD_ACTOR, "b1", WHOLE, 12, JANE_D3, BOB, MIA, agent=PERSON)],
             lambda r: r.received[-1].status == "refused" and ("Jane Doe", JANE["label"]) in posts(r)),
    Scenario("A human update without a person id is still used", "Used at once, as a civicpatch user's edit",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE_D3, BOB, MIA, agent={"type": "human"})],
             lambda r: r.received[-1].status == "accepted" and ("Jane Doe", JANE_D3["label"]) in posts(r)
             and not r.roster.reviews),
    Scenario("A newer scrape disagrees with a person-checked update", "The person's word stands",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE_D3, BOB, MIA, agent=PERSON), scrape("s2", 13, JANE, BOB, MIA)],
             lambda r: ("Jane Doe", JANE_D3["label"]) in posts(r) and ("Jane Doe", JANE["label"]) not in posts(r)),
    Scenario("Two person-checked updates disagree", "The most recent wins",
             BASE + [event(EMPOWERED, "e1", WHOLE, 12, JANE_D3, BOB, MIA, agent=PERSON),
                     event(OTHER, "o1", WHOLE, 13, JANE, BOB, MIA, agent=PERSON)],
             lambda r: ("Jane Doe", JANE["label"]) in posts(r) and ("Jane Doe", JANE_D3["label"]) not in posts(r)),
]

WEAKNESSES: list[Scenario] = [
    Scenario("Two different people named Jane Doe", "Treated as one Jane holding both posts; Bob's post goes to her",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA),
                     event(EMPOWERED, "e1", WHOLE, 12, JANE, {**JANE, "label": BOB["label"]}, MIA)],
             lambda r: sorted(p.name for p in r.roster.people[COUNCIL].values()) == ["Jane Doe", "Jane Doe", "Mia Lee"]
             and not r.roster.reviews),
    Scenario("A second Jane Doe is listed beside Bob, who stays", "Not held: she is taken for the Jane we know",
             BASE + [event(EMPOWERED, "e0", WHOLE, 11, JANE, BOB, MIA),
                     event(EMPOWERED, "e1", WHOLE, 12, JANE, {**JANE, "label": BOB["label"]}, BOB, MIA)],
             lambda r: not r.roster.reviews and "Bob Ray" in {p.name for p in r.roster.people[COUNCIL].values()}),
    Scenario("A roster drops people a few at a time and gets past the hold",
             "Only Jane is left and nothing is held",
             BASE + [event(BAD_ACTOR, "b0", WHOLE, 11, JANE, BOB, MIA), event(BAD_ACTOR, "b1", WHOLE, 12, JANE, MIA),
                     event(BAD_ACTOR, "b2", WHOLE, 13, JANE)],
             lambda r: names(r) == {"Jane Doe"} and not r.roster.reviews),
    Scenario("A partner brings someone back by listing them again",
             "Bob comes back and nothing is held",
             BASE + [event(OTHER, "o0", WHOLE, 11, JANE, BOB, MIA), event(OTHER, "o1", WHOLE, 12, JANE, MIA),
                     event(BAD_ACTOR, "b0", WHOLE, 11, JANE, BOB, MIA), event(BAD_ACTOR, "b1", WHOLE, 12, JANE, MIA),
                     event(BAD_ACTOR, "b2", WHOLE, 13, JANE, BOB, MIA)],
             lambda r: "Bob Ray" in names(r) and not r.roster.reviews),
]
SCENARIOS: list[Scenario] = [*_CORE, *_MORE_1, *_MORE_2, *_MORE_3, *_MORE_4, *WEAKNESSES]


def scenario_policy(scenario: Scenario) -> Policy:
    return with_verified(POLICY, "x.example", "y.example", BAD_ACTOR, *PARTNERS)


def results() -> list[tuple[Scenario, Result, bool]]:
    return [(s, r, s.check(r)) for s in SCENARIOS for r in [run(s.steps, scenario_policy(s), ADAPTERS_V1)]]
