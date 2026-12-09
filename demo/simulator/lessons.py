"""What each scenario tells us, in plain words, keyed by scenario title."""

from dataclasses import dataclass
from typing import Literal

Call = Literal["", "obvious fix", "your call", "check on real data"]


@dataclass(frozen=True)
class Lesson:
    group: str
    meaning: str
    fix: str = ""
    call: Call = ""


SAFE_INTAKE = "Nothing bad gets in silently"
TRUST = "The trust rule works"
ORDER = "Order by the date a publisher saw it"
UNDO = "Mistakes can be undone"
SHAPE = "The update format works"
QUEUE = "The review queue stays current"
HUMAN_MARK = "Person-checked updates"

LESSONS: dict[str, Lesson] = {
    "Scrape alone": Lesson(SHAPE, "civicpatch counts as a publisher."),
    "Verified whole roster agrees": Lesson(TRUST, "The roster does not change, because both sources list the same people."),
    "Verified whole roster adds a person": Lesson(TRUST, "Sam is added, because a publisher lists him and nobody contradicts it."),
    "Verified whole roster omits Bob": Lesson(TRUST, "Bob is removed, because the same publisher listed him in its previous roster and no longer does."),
    "Later scrape still lists Bob after verified said he left": Lesson(
        TRUST, "Bob stays removed, because the publisher's view changed more recently than civicpatch's."),
    "Change adds an email to Jane only": Lesson(SHAPE, "Jane gets the new email address. Nobody else is affected."),
    "Change ends Bob's term": Lesson(SHAPE, "Bob stays. People changes can't remove anyone, so the end date is only shown on his record. To remove him, send an organization roster without him."),
    "Older update arrives after a newer one": Lesson(ORDER, "The older update isn't used, because we already have a newer one."),
    "Same update sent twice": Lesson(SAFE_INTAKE, "The second copy is ignored, because its id was already received."),
    "An id reused for different content": Lesson(
        SAFE_INTAKE, "The second update is refused, because that id already holds different content. Use a new id for each update."),
    "An update without a dataschema": Lesson(SHAPE, "The update is held, because we can't tell which version of the format it follows."),
    "Whole roster for an organization we can't match": Lesson(SAFE_INTAKE, "The update is held until we can tell which organization it is for."),
    "Publisher renames `name` to `full_name`, then the adapter is fixed and replayed": Lesson(
        SAFE_INTAKE, "We hold the update, fix our side, and then use it. The publisher doesn't need to send it again."),
    "Name variant: 'Jane A. Doe' in a verified whole roster": Lesson(
        "Name matching", "Jane A. Doe is the same person as Jane Doe, so she keeps her history. civicpatch "
        "matches names the same way for every source.", "", ""),
    "Verified 'whole' roster covers the council but not the mayor": Lesson(
        "Coverage", "The mayor stays, because this publisher has never listed the mayor.",
        "Decided."),
    "Verified whole roster is empty (a publisher bug)": Lesson(
        "Bad files", "The roster isn't used and a review opens, because it leaves out everyone.", "Decided."),
    "Two verified publishers disagree, each sending in turn": Lesson(
        "Disagreement", "Bob comes back, because z.example's first roster on Dec 13 is newer than other.example dropping him on Dec 12. A new publisher's out-of-date first roster can undo a departure. Nothing notices this today."),
    "Change adds a person no roster has listed": Lesson(SHAPE, "Sam is added."),
    "Email replaced by a change while the page still prints the old one": Lesson(
        "Contact details", "Jane's email is the new one, because the publisher sent it most recently."),
    "Rolling back a bad verified update": Lesson(UNDO, "The roster returns to its state before the update."),
    "A review closes once newer data settles its post": Lesson(QUEUE, "Newer data already put Jane in that post, so the old review closes."),
    "A people change about Bob leaves the review about Jane open": Lesson(QUEUE, "The change says nothing about Jane, so her review stays open."),
    "A review nobody answers expires after 7 days": Lesson(QUEUE, "Nobody answered in 7 days, so it closes. The next send raises it again if it still differs."),
    "Two publishers' reviews of the same post": Lesson(QUEUE, "The newer claim about the post wins, so the older review closes."),
    "A person-checked roster moves Jane": Lesson(HUMAN_MARK, "A person checked it, so it is used at once, like an edit by a civicpatch user."),
    "A person-checked update from a key without permission": Lesson(HUMAN_MARK, "Refused: this key may not send human updates."),
    "A human update without a person id is still used": Lesson(HUMAN_MARK, "The id is optional, so it counts as a civicpatch user's edit like any human update."),
    "A newer scrape disagrees with a person-checked update": Lesson(HUMAN_MARK, "The person's word stands over the newer scrape."),
    "Two person-checked updates disagree": Lesson(HUMAN_MARK, "The more recent person-checked update wins."),
    "Publisher removed from the verified list": Lesson(UNDO, "We stop trusting the publisher and stop using its updates."),
    "Change older than the same publisher's whole roster": Lesson(ORDER, "The change isn't used, because the same publisher's organization roster is newer."),
    "Seen date far in the future": Lesson("Bad dates", "We use the time we got the update instead, so later updates still count.", "Decided."),
    "One person, two offices, sent as two records": Lesson(SHAPE, "Mia holds both offices."),
    "Same seen date, same trust, disagreeing": Lesson(TRUST, "Bob stays. Both views date from Dec 12, so the one we received later wins."),
    "A record names no organization": Lesson("Organizations", "That record is held. The rest of the update is applied, and nobody is removed."),
    "A record names no organization, but we already hold that person in that office": Lesson(
        "Organizations", "We put the record in the organization where we already have that person."),
    "A publisher names the council differently": Lesson("Organizations", "Those records are held until we can match the name. Nobody is removed."),
    "A publisher's roster leaves out a whole organization we have": Lesson("Organizations", "The parks board does not change, because this publisher does not cover it."),
    "A publisher places the mayor in a different organization than we do": Lesson("Organizations", "A review opens to decide which organization is right."),
    "Publisher X tracks 6 offices, Y tracks 7: Y's seventh is kept": Lesson("Different coverage", "All seven people stay, because X never listed the seventh office."),
    "Y reports the seventh office's holder left": Lesson("Different coverage", "The seventh person is removed, because Y listed them before."),
    "X drops someone Y still lists": Lesson("Different coverage", "P1 leaves, because X dropping P1 is more recent than Y's view."),
    "Stale data re-sent with today's date brings back someone who left": Lesson(
        "Stale data", "Bob comes back, because listing him again is a change of view. Nothing notices this today."),
    "A second verified partner adds someone": Lesson(TRUST, "Sam is added, because the second publisher's update is used like the first's."),
    "A civicpatch user adds someone no publisher lists": Lesson("People in the app", "Sam stays, because a civicpatch user's edit stands until it is undone."),
    "A verified partner later drops someone a civicpatch user added": Lesson(
        "People in the app", "Sam stays, because a civicpatch user's edit outranks every publisher."),
    "A civicpatch user removes Bob, then the next roster still lists him": Lesson(
        "People in the app", "Bob stays removed, because a civicpatch user's edit outranks civicpatch."),
    "A civicpatch user removes Bob and nothing newer arrives": Lesson("People in the app", "Bob stays removed."),
    "civicpatch drops Bob after a partner still lists him": Lesson(
        TRUST, "Bob is removed, because civicpatch changed its view after the publisher last did. They rank the same."),
    "A people change with no email keeps the email we have": Lesson(
        "Contact details", "Jane keeps her email, because the update gives no email."),
    "A roster swaps two council members' districts": Lesson(
        "Checks", "The update is held for review, because it moves Jane and Bob to each other's posts. "
        "A misread district looks just like this."),
    "A roster lists a second person in Jane's post while she stays": Lesson(
        "Checks", "The update is held for review, because Jane is still listed in District 1. A "
        "second holder usually means a duplicate or a wrong name."),
    "A publisher corrects an email it got wrong": Lesson(
        "Contact details", "The corrected email is used, because it is the more recent change. The publisher "
        "only sends the update again with the right value."),
    "Two different people named Jane Doe": Lesson(
        "Weakness", "We take both records for one Jane Doe holding two posts, because records with one name "
        "in one place are one person. If they are two people, nothing notices this today."),
    "A second Jane Doe is listed beside Bob, who stays": Lesson(
        "Weakness", "Nothing is held, because the second Jane Doe is taken for the Jane we know, now in two "
        "posts. Nothing notices this today."),
    "A stolen key adds twenty made-up people": Lesson(
        "Checks", "The update is held for review, because none of the twenty posts exist. Nobody is "
        "added until a user approves it."),
    "A roster drops people a few at a time and gets past the hold": Lesson(
        "Weakness", "Only Jane is left and nothing is held, because no single roster drops more than half. Nothing notices this today."),
    "A partner brings someone back by listing them again": Lesson(
        "Weakness", "Bob comes back, because listing him again is a change of view, and any publisher can "
        "change its view at any time. Nothing notices this today."),
    "Six verified partners notice Bob leaving at different times": Lesson(
        ORDER, "Bob leaves on Dec 20 and stays gone. The slow publishers keep sending him, but their view hasn't changed since Dec 10."),
    "A partner lists Bob again after he left": Lesson(ORDER, "Bob comes back, because listing him again is a new change of view."),
}


SHORT: dict[str, str] = {
    "Scrape alone": "Starting point",
    "Verified whole roster agrees": "Sources agree",
    "Verified whole roster adds a person": "New person added",
    "Verified whole roster omits Bob": "Someone left",
    "Later scrape still lists Bob after verified said he left": "civicpatch disagrees later",
    "Change adds an email to Jane only": "Email added",
    "Change ends Bob's term": "End date in people changes",
    "Older update arrives after a newer one": "Old update arrives late",
    "Same update sent twice": "Sent twice",
    "An id reused for different content": "Id reused",
    "An update without a dataschema": "No dataschema",
    "Whole roster for an organization we can't match": "Unknown board",
    "Publisher renames `name` to `full_name`, then the adapter is fixed and replayed": "Format changed",
    "Name variant: 'Jane A. Doe' in a verified whole roster": "Name spelled differently",
    "Verified 'whole' roster covers the council but not the mayor": "Mayor not covered",
    "Verified whole roster is empty (a publisher bug)": "Empty roster",
    "Two verified publishers disagree, each sending in turn": "Two publishers disagree",
    "Change adds a person no roster has listed": "Person added by change",
    "Email replaced by a change while the page still prints the old one": "Email replaced",
    "Rolling back a bad verified update": "Undo an update",
    "A review closes once newer data settles its post": "Review settled by newer data",
    "A people change about Bob leaves the review about Jane open": "Unrelated change keeps review",
    "A review nobody answers expires after 7 days": "Review expires",
    "Two publishers' reviews of the same post": "Newer review replaces older",
    "A person-checked roster moves Jane": "Person-checked roster",
    "A person-checked update from a key without permission": "Human mark without permission",
    "A human update without a person id is still used": "Human mark without an id",
    "A newer scrape disagrees with a person-checked update": "Scrape against a person",
    "Two person-checked updates disagree": "Two people disagree",
    "Publisher removed from the verified list": "No longer trusted",
    "Change older than the same publisher's whole roster": "Old change, newer roster",
    "Seen date far in the future": "Date in the future",
    "One person, two offices, sent as two records": "Two offices",
    "Same seen date, same trust, disagreeing": "Same-day tie",
    "Stale data re-sent with today's date brings back someone who left": "Stale data, fresh date",
    "A record names no organization": "No organization given",
    "A record names no organization, but we already hold that person in that office": "No organization, known office",
    "A publisher names the council differently": "Council named differently",
    "A publisher's roster leaves out a whole organization we have": "Board not covered",
    "A publisher places the mayor in a different organization than we do": "Mayor placed elsewhere",
    "Publisher X tracks 6 offices, Y tracks 7: Y's seventh is kept": "Publishers cover different offices",
    "Y reports the seventh office's holder left": "Seventh office ends",
    "X drops someone Y still lists": "Publishers disagree on one office",
    "A second verified partner adds someone": "Second publisher",
    "A civicpatch user adds someone no publisher lists": "User adds someone",
    "A verified partner later drops someone a civicpatch user added": "Publisher disagrees with a user",
    "A civicpatch user removes Bob, then the next roster still lists him": "Removed, then listed again",
    "A civicpatch user removes Bob and nothing newer arrives": "Removed by a user",
    "civicpatch drops Bob after a partner still lists him": "civicpatch changes last",
    "A people change with no email keeps the email we have": "No email sent",
    "A roster swaps two council members' districts": "Districts swapped",
    "A roster lists a second person in Jane's post while she stays": "Second person in one post",
    "A publisher corrects an email it got wrong": "Corrected email",
    "Two different people named Jane Doe": "Same name, two people",
    "A second Jane Doe is listed beside Bob, who stays": "Same name, beside a holder",
    "A stolen key adds twenty made-up people": "Stolen key",
    "A roster drops people a few at a time and gets past the hold": "Drops a few at a time",
    "A partner brings someone back by listing them again": "Publisher lists someone again",
    "Six verified partners notice Bob leaving at different times": "Six publishers",
    "A partner lists Bob again after he left": "Real comeback",
}
