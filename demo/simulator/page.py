"""Pieces of the page for one case: its story, the JSON sent, and its pictures."""

import html
import json
from pathlib import Path

from adapters import ADAPTERS_V1, ORGANIZATION_ROSTER, PEOPLE_CHANGES
from engine import Approve, ReplayFlagged, Result, Rollback, Send, SetAdapters, SetPolicy, Step, run
from humans import Claim
from lessons import SHORT
from model import SCRAPE
from scenarios import COUNCIL, Scenario, results, scenario_policy
from publisher_page import COUNCIL_NAME, SUBJECT
from scenarios import MAYOR_OFFICE, PARKS
from visuals import Sent, day_date, day_words, offices_table, timeline

# civicpatch.org's stylesheets and fonts, from a civicpatch-tools checkout beside this repo.
FRONTEND = Path(__file__).resolve().parents[3] / "civicpatch-tools/civicpatch.org/src/frontend"
APP_CSS = ["tokens", "elements", "typography", "controls", "layout", "styles", "utilities", "fonts"]
KIND_WORDS = {ORGANIZATION_ROSTER: "an organization roster", PEOPLE_CHANGES: "people changes"}
STATUS_WORDS = {"accepted": "Used.", "duplicate": "Ignored, because we already have this id.",
                "flagged": "Held until we can read it and place it.",
                "refused": "Refused: this key may not send human updates."}

STYLE = """
/* A page for reading, not civicpatch.org's dense app: the reader's own browser size as the base (the app pins
   15px), and its small sizes raised so nothing falls below 13px at that base. */
:root { font-size: 100%; }
/* The app's ring is its action colour at 25%, under the 3:1 a focus indicator needs; the link colour clears it. */
:root { --action-focus: var(--link); }
.sim { --font-size-xs: 0.8125rem; --font-size-sm: 0.875rem; --font-size-md: 1rem; --font-size-base: 1.0625rem;
  font-size: 1.0625rem; line-height: 1.6; }
.sim { max-width: 48rem; margin-inline: auto; padding: 1.5rem var(--page-gutter) 3rem; }
.sim h1 { font-size: var(--font-size-title); margin-bottom: 0.25rem; }
.sim h2 { font-size: var(--font-size-lg); margin-top: 2rem; border-bottom: 1px solid var(--border-subtle); }
.sim dialog h2 { margin-top: 0; border-bottom: none; }
.sim .lede { color: var(--text-muted); }
.verdict { background: var(--rail-tint); border-radius: var(--rail-radius); padding: 0.75rem 1rem; }
.case { padding: 1rem 1.25rem; margin: 0.75rem 0; border-radius: var(--rail-radius); }
.case--gap { background: var(--disp-tint); }
.case--works { background: var(--self-tint); }
.case h3 { font-size: var(--font-size-base); margin: 0; }
.sim h3.group { font-size: var(--font-size-base); margin: 1.25rem 0 0.25rem; color: var(--text-muted); }
.case p { margin: 0.35rem 0; }
.case .fix { font-weight: 600; }
.call { font-size: var(--font-size-xs); font-family: var(--font-mono); text-transform: uppercase; }
.case ol { margin: 0.35rem 0; padding-left: 1.25rem; font-size: var(--font-size-md); }
.case .after { font-size: var(--font-size-md); }
.case details.steps { margin-top: 0.75rem; }
.case details.steps > summary { padding: 0.25rem 0; }
.case details.steps[open] > summary { margin-bottom: 0.5rem; }
.case details.steps ol { margin: 0; padding-left: 1.5rem; }
.case details.steps li { margin-bottom: 0.75rem; line-height: 1.55; }
.case details.steps li:last-child { margin-bottom: 0; }
.case details.steps .after { margin: 1rem 0 0.25rem; padding-top: 0.75rem; border-top: 1px solid var(--border-subtle); }
.muted { color: var(--text-muted); }
.toc ul { columns: 2 12rem; padding-left: 1.1rem; margin: 0.25rem 0 0.75rem; font-size: var(--font-size-md); }
.toc h3 { font-size: var(--font-size-sm); color: var(--text-muted); margin: 0.75rem 0 0; }
.case h3 a.top { font-size: var(--font-size-xs); font-weight: 400; float: right; }
.case { scroll-margin-top: 1rem; }
a.to-top { position: fixed; right: 1rem; bottom: 1rem; padding: 0.4rem 0.8rem; border-radius: var(--rail-radius);
  background: var(--rail-tint); border: 1px solid var(--border-subtle); font-size: var(--font-size-sm); }
ol.jsonl { font-size: var(--font-size-sm); padding-left: 3.5rem; }
ol.jsonl li { padding: 0.4rem 0.5rem; margin-bottom: 0.4rem; background: var(--surface); border-radius: var(--rail-radius);
  overflow-wrap: anywhere; }
ol.jsonl li::marker { color: var(--text-muted); content: "line " counter(list-item) "  "; }
pre.payload, pre.try { white-space: pre-wrap; overflow-wrap: anywhere; font-size: var(--font-size-sm); }
svg.timeline { width: 100%; height: auto; margin: 0.5rem 0; font-family: var(--font-sans); }
svg.timeline .lane { font-size: 12px; fill: var(--text); }
svg.timeline .day { font-size: 10px; fill: var(--text-muted); }
svg.timeline a.mark { cursor: pointer; }
button.json-button { font-size: var(--font-size-xs); padding: 0.05rem 0.4rem; margin-left: 0.25rem; }
svg.timeline .rail { stroke: var(--border-subtle); stroke-width: 2; }
table.offices { width: 100%; border-collapse: collapse; font-size: var(--font-size-md); margin: 0.25rem 0; }
table.offices th { text-align: left; font-size: var(--font-size-xs); color: var(--text-muted); font-weight: 600; }
table.offices td, table.offices th { padding: 0.3rem 0.4rem; border-bottom: 1px solid var(--border-subtle); }
/* A publisher is one name, so it never breaks mid-word; the office column takes the wrapping. */
table.offices td[data-label=From] { white-space: nowrap; overflow-wrap: normal; }
/* The app fixes every table to equal columns; these size to their content instead. */
table.offices, table.spec { table-layout: auto; }
@media (max-width: 40rem) {
  table.offices thead { display: none; }
  table.offices tr { display: grid; grid-template-columns: 1fr 1fr auto; column-gap: 0.5rem;
    padding: 0.4rem 0.4rem; border-bottom: 1px solid var(--border-subtle); }
  table.offices td { border: none; padding: 0.1rem 0; }
  table.offices td:first-child, table.offices td[data-label=From] { grid-column: 1 / -1; }
  table.offices td:first-child { font-weight: 600; }
  table.offices td[data-label]::before { content: attr(data-label) ": "; color: var(--text-muted);
    font-size: var(--font-size-xs); }
  table.offices td[data-label=From]:empty { display: none; }
}
tr.row--joined { background: var(--self-tint); }
tr.row--left { background: var(--disp-tint); }
tr.row--asked { background: var(--diff-tint); }
/* Muted grey on these tints falls under 4.5:1 in dark; full-strength text keeps every theme readable. */
tr.row--joined, tr.row--left, tr.row--asked { --text-muted: var(--text); }
.case--gap, .case--works, .case--story { background: var(--rail-tint); }
.case--gap { outline: 2px solid var(--disp-tint); }
.legend { display: flex; flex-wrap: wrap; gap: 0.5rem 1rem; font-size: var(--font-size-sm); align-items: center; }
.legend svg { vertical-align: middle; }
.legend .sw { display: inline-block; width: 1rem; height: 0.8rem; vertical-align: middle; }
"""


def _names(records: object) -> str:
    if not isinstance(records, list):
        return "nobody"
    parts = []
    for item in records:
        if isinstance(item, dict):
            name = item.get("name") or item.get("full_name") or "?"
            parts.append(str(name))
    return ", ".join(parts) or "nobody"


# The simulation names organizations by key; the JSON shows what a publisher would write.
ORGANIZATION_NAMES = {COUNCIL: COUNCIL_NAME, MAYOR_OFFICE: "Office of the Mayor", PARKS: "Board of Park Commissioners",
                      "zoning-board": "Zoning Board of Adjustment"}


def _record(item: object, subject: str) -> object:
    if not isinstance(item, dict) or "organization_label" not in item:
        return item
    label = item["organization_label"]
    # The simulation's subject is the organization; a record left naming the council belongs to it.
    if label == COUNCIL and subject != COUNCIL:
        label = subject
    return {**item, "organization_label": ORGANIZATION_NAMES.get(str(label), label)}


def _event(step: Send) -> dict[str, object]:
    body = step.raw.body
    data = body.get("data")
    records = data.get("records") if isinstance(data, dict) else None
    shown = {**body, "subject": SUBJECT}
    if str(body.get("time")).isdigit():
        shown["time"] = f"{day_date(int(str(body['time']))).isoformat()}T09:00:00Z"
    if isinstance(records, list):
        shown["data"] = {**data, "records": [_record(item, str(body.get("subject"))) for item in records]}
    return {"specversion": "1.0", "id": step.raw.id, "source": f"https://{step.raw.publisher}", **shown}


def _hint(scenario: Scenario) -> str:
    if not any(isinstance(step, Send) for step in scenario.steps):
        return ""
    return "<p class=muted>Select a mark, or JSON in Step by step, to see what was sent.</p>"


def _send_words(step: Send, outcome: str, dialog_id: str) -> str:
    body = step.raw.body
    who = "civicpatch" if step.raw.publisher == SCRAPE else step.raw.publisher
    kind = KIND_WORDS.get(str(body.get("type")), "an update")
    data = body.get("data")
    names = _names(data.get("records") if isinstance(data, dict) else None)
    subject = str(body.get("subject"))
    place = "" if subject == COUNCIL else f" for {ORGANIZATION_NAMES.get(subject, subject)}"
    time = str(body.get("time"))
    when = day_words(int(time)) if time.isdigit() else time
    button = (f"<button type=button class=json-button "
              f"onclick=\"document.getElementById('{dialog_id}').showModal()\">JSON</button>")
    return (f"On {when}, {who} sends {kind}{place} listing {names}. "
            f"<span class=muted>{outcome}</span> {button}")


def _step_words(scenario: Scenario, index: int, step: Step) -> str:
    if isinstance(step, Send):
        prefix = run(scenario.steps[: index + 1], scenario_policy(scenario), ADAPTERS_V1)
        outcome = STATUS_WORDS[prefix.received[-1].status] if prefix.received else ""
        if any(f" {step.raw.id} from " in line and "held" in line for line in prefix.roster.reviews):
            outcome = "Held for review."
        return _send_words(step, html.escape(outcome), f"{anchor(scenario)}-{index}")
    if isinstance(step, Claim):
        verb = "adds" if step.kind == "accept" else "removes"
        return f"On {day_words(step.day)}, a civicpatch user {verb} {html.escape(step.name)} ({html.escape(step.label)})."
    if isinstance(step, SetAdapters):
        return "We fix our side to read the new format."
    if isinstance(step, ReplayFlagged):
        return "We read the held updates again."
    if isinstance(step, Rollback):
        return f"We undo update {html.escape(step.id)} from {html.escape(step.publisher)}."
    if isinstance(step, Approve):
        return f"A civicpatch user approves update {html.escape(step.id)} from {html.escape(step.publisher)}."
    if isinstance(step, SetPolicy):
        return "We revoke the publisher's key."
    return ""


def _after(result: Result) -> str:
    people = result.roster.people.get(COUNCIL, {})
    roster = ", ".join(html.escape(p.name) for p in people.values()) or "nobody"
    asked = " A review is open." if result.roster.reviews else ""
    return f"<p class=after><b>Council after:</b> {roster}.{asked}</p>"


def _sent(scenario: Scenario) -> list[Sent]:
    sent = []
    for index, step in enumerate(scenario.steps):
        if isinstance(step, Claim):
            sent.append(Sent("civicpatch user", step.day, False, "person"))
            continue
        if not isinstance(step, Send):
            continue
        prefix = run(scenario.steps[: index + 1], scenario_policy(scenario), ADAPTERS_V1)
        day = min(int(str(step.raw.body.get("time"))), step.raw.received_at)
        whole = step.raw.body.get("type") == ORGANIZATION_ROSTER
        sent.append(Sent(step.raw.publisher, day, whole, prefix.received[-1].status,
                         json.dumps(_event(step), indent=2), index))
    return sent


def picture(scenario: Scenario, result: Result) -> str:
    before = run(scenario.steps[:-1], scenario_policy(scenario), ADAPTERS_V1).roster
    return timeline(_sent(scenario), anchor(scenario)) + _hint(scenario) + offices_table(before, result.roster)


def _story(scenario: Scenario, result: Result) -> str:
    steps = "".join(f"<li>{_step_words(scenario, i, s)}</li>" for i, s in enumerate(scenario.steps))
    return f"<details class=steps><summary>Step by step</summary><ol>{steps}</ol>{_after(result)}</details>"


LEGEND = (
    "<div class=legend>"
    "<span><svg width=16 height=16><rect x=1 y=1 width=14 height=14 rx=2 style='fill: var(--success)'/></svg> organization roster, used</span>"
    "<span><svg width=16 height=16><circle cx=8 cy=8 r=7 style='fill: var(--success)'/></svg> change, used</span>"
    "<span><svg width=16 height=16><circle cx=8 cy=8 r=7 style='fill: var(--warning)'/></svg> held</span>"
    "<span><svg width=16 height=16><circle cx=8 cy=8 r=6 style='fill: none; stroke: var(--text-muted); stroke-width: 2'/></svg> ignored</span>"
    "<span><svg width=16 height=16><polygon points='8,1 15,8 8,15 1,8' style='fill: var(--text)'/></svg> civicpatch user edit</span>"
    "<span><span class=sw style='background: var(--self-tint)'></span> joined</span>"
    "<span><span class=sw style='background: var(--disp-tint)'></span> left</span>"
    "<span><span class=sw style='background: var(--diff-tint)'></span> under review</span>"
    "</div>"
)


def anchor(scenario: Scenario) -> str:
    return "".join(c if c.isalnum() else "-" for c in SHORT[scenario.title].lower()).strip("-")


def heading(scenario: Scenario) -> str:
    return (f"<h3>{html.escape(SHORT[scenario.title])} <a class=top href=#contents>contents</a></h3>")
