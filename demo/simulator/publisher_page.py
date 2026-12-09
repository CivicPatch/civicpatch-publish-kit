"""What a publisher sees in each scenario, and the sample updates to send."""

import json

from adapters import DATASCHEMA_V1, ORGANIZATION_ROSTER, PEOPLE_CHANGES

USED = "Updates used"
WAITS = "Updates held for review"
ASIDE = "Records held"
NO_EFFECT = "Updates with no effect"
PEOPLE = "Edits by civicpatch users"
UNDO = "Updates undone"

OUTCOME: dict[str, str] = {
    "Verified whole roster agrees": USED,
    "Verified whole roster adds a person": USED,
    "Verified whole roster omits Bob": USED,
    "Change adds an email to Jane only": USED,
    "Change ends Bob's term": USED,
    "Change adds a person no roster has listed": USED,
    "One person, two offices, sent as two records": USED,
    "Email replaced by a change while the page still prints the old one": USED,
    "A record names no organization, but we already hold that person in that office": USED,
    "Publisher X tracks 6 offices, Y tracks 7: Y's seventh is kept": USED,
    "Y reports the seventh office's holder left": USED,
    "Later scrape still lists Bob after verified said he left": USED,
    "Verified whole roster is empty (a publisher bug)": WAITS,
    "X drops someone Y still lists": USED,
    "Same seen date, same trust, disagreeing": USED,
    "A publisher places the mayor in a different organization than we do": WAITS,
    "Whole roster for an organization we can't match": ASIDE,
    "Publisher renames `name` to `full_name`, then the adapter is fixed and replayed": ASIDE,
    "A record names no organization": ASIDE,
    "A publisher names the council differently": ASIDE,
    "Older update arrives after a newer one": NO_EFFECT,
    "Same update sent twice": NO_EFFECT,
    "An id reused for different content": NO_EFFECT,
    "An update without a dataschema": WAITS,
    "Change older than the same publisher's whole roster": NO_EFFECT,
    "Verified 'whole' roster covers the council but not the mayor": NO_EFFECT,
    "Name variant: 'Jane A. Doe' in a verified whole roster": USED,
    "A publisher's roster leaves out a whole organization we have": NO_EFFECT,
    "Seen date far in the future": NO_EFFECT,
    "Publisher removed from the verified list": NO_EFFECT,
    "A second verified partner adds someone": USED,
    "A civicpatch user adds someone no publisher lists": PEOPLE,
    "A verified partner later drops someone a civicpatch user added": PEOPLE,
    "A civicpatch user removes Bob, then the next roster still lists him": PEOPLE,
    "A civicpatch user removes Bob and nothing newer arrives": PEOPLE,
    "civicpatch drops Bob after a partner still lists him": USED,
    "A people change with no email keeps the email we have": USED,
    "A roster swaps two council members' districts": WAITS,
    "A roster lists a second person in Jane's post while she stays": WAITS,
    "A publisher corrects an email it got wrong": USED,
    "A stolen key adds twenty made-up people": WAITS,
    "Six verified partners notice Bob leaving at different times": USED,
    "A partner lists Bob again after he left": USED,
    "Rolling back a bad verified update": UNDO,
    "A review closes once newer data settles its post": NO_EFFECT,
    "A people change about Bob leaves the review about Jane open": WAITS,
    "A review nobody answers expires after 7 days": NO_EFFECT,
    "Two publishers' reviews of the same post": WAITS,
    "A person-checked roster moves Jane": USED,
    "A person-checked update from a key without permission": NO_EFFECT,
    "A human update without a person id is still used": USED,
    "A newer scrape disagrees with a person-checked update": USED,
    "Two person-checked updates disagree": USED,
}

SUBJECT = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
COUNCIL_NAME = "Seattle City Council"


def _event(id: str, kind: str, time: str, records: list[dict[str, object]]) -> dict[str, object]:
    if kind != ORGANIZATION_ROSTER:
        data: dict[str, object] = {"records": records}
    else:
        # A roster names its organization once; its records leave it out.
        data = {"organization_label": COUNCIL_NAME,
                "records": [{k: v for k, v in r.items() if k != "organization_label"} for r in records]}
    return {"specversion": "1.0", "id": id, "source": "https://example.org", "type": kind,
            "subject": SUBJECT, "time": time, "dataschema": DATASCHEMA_V1, "data": data}


SAMPLES: list[tuple[str, str, dict[str, object]]] = [
    ("An organization roster", "Everyone in one organization on the day you checked it.",
     _event("ev-000123", ORGANIZATION_ROSTER, "2026-12-01T17:00:00Z", [
         {"name": "Jane Doe", "label": "Council Member, District 1", "organization_label": COUNCIL_NAME,
          "email": "jane.doe@seattle.gov", "source_url": "https://www.seattle.gov/council/doe"},
         {"name": "Bob Ray", "label": "Council Member, District 2", "organization_label": COUNCIL_NAME,
          "source_url": "https://www.seattle.gov/council/ray"},
         {"name": "Mia Lee", "label": "Council President, Position 8", "organization_label": COUNCIL_NAME,
          "source_url": "https://www.seattle.gov/council/lee"}])),
    ("Someone left", "An organization roster without them. Bob Ray was on your last roster, and he isn't on this one.",
     _event("ev-000124", ORGANIZATION_ROSTER, "2026-12-02T09:00:00Z", [
         {"name": "Jane Doe", "label": "Council Member, District 1", "organization_label": COUNCIL_NAME,
          "source_url": "https://www.seattle.gov/council/doe"},
         {"name": "Mia Lee", "label": "Council President, Position 8", "organization_label": COUNCIL_NAME,
          "source_url": "https://www.seattle.gov/council/lee"}])),
    ("A second email", "Jane has a second official email address, so it comes as a second record for the same office. Fields you leave out are not changed.",
     _event("ev-000125", PEOPLE_CHANGES, "2026-12-03T09:00:00Z", [
         {"name": "Jane Doe", "label": "Council Member, District 1", "organization_label": COUNCIL_NAME,
          "email": "district1@seattle.gov", "source_url": "https://www.seattle.gov/council/doe"}])),
]

JSONL = "\n".join(json.dumps(sample) for _, _, sample in SAMPLES[1:])
