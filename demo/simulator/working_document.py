"""The working document: how publishers send updates, then how civicpatch resolves every case."""

import html
import json

from lessons import LESSONS, SHORT
from adapters import ADAPTERS_V1
from engine import run
from page import APP_CSS, LEGEND, STYLE, _hint, _sent, _story, anchor, heading
from scenarios import scenario_policy
from visuals import dialogs_only, offices_table, timeline
from publisher_page import OUTCOME, SAMPLES
from copy_text import part_one as copied_part_one
from scenarios import WEAKNESSES
from engine import Result
from scenarios import Scenario, results

DATE = "2026-12-06"


DOCUMENT_STYLE = """
.document .theme-toggle { float: right; margin-top: 0.5rem; font-size: var(--font-size-sm); }
.document h2 { counter-increment: none; }
.document h2.part { font-size: var(--font-size-title); border-bottom: 2px solid var(--text); margin-top: 3rem; }
.document .meta { font-family: var(--font-mono); font-size: var(--font-size-sm); color: var(--text-muted); }
.document table.spec { width: 100%; border-collapse: collapse; font-size: var(--font-size-md); }
.document table.spec td, .document table.spec th { text-align: left; vertical-align: top; padding: 0.3rem 0.4rem;
  border-bottom: 1px solid var(--border-subtle); }
.document ol.rules > li, .document ul.checks > li { margin: 0.35rem 0; }
.document .open { font-family: var(--font-mono); font-size: var(--font-size-xs); color: var(--text-muted); }
.document table.spec code { overflow-wrap: anywhere; }
@media (max-width: 40rem) {
  .document table.spec thead { display: none; }
  .document table.spec tr { display: grid; grid-template-columns: auto 1fr; column-gap: 0.75rem;
    padding: 0.5rem 0; border-bottom: 1px solid var(--border-subtle); }
  .document table.spec td { border: none; padding: 0.1rem 0; }
  .document table.spec td:nth-child(3), .document table.spec td:nth-child(4) { grid-column: 1 / -1; }
  .document table.spec td[data-label]::before { content: attr(data-label) ": "; color: var(--text-muted);
    font-size: var(--font-size-xs); }
}
.document code.example { overflow-wrap: anywhere; font-size: var(--font-size-xs); }
.document ol.toc-list { list-style: none; padding-left: 0; font-size: var(--font-size-md); }
.document ol.toc-list ul { columns: 2 12rem; padding-left: 1rem; }
.document details > summary { cursor: pointer; }
.document details > summary h2 { display: inline; }
"""




def _processing() -> str:
    return (
        "<ol class=rules>"
        "<li>When sources disagree, the first of these that applies wins:<ol>"
        "<li>A civicpatch user's edit.</li>"
        "<li>The most recent change. Publishers and civicpatch count the same. Sending the same data again "
        "isn't a change.</li>"
        "<li>On the same <code>time</code>, the update that arrived last.</li>"
        "</ol></li>"
        "<li>Some updates trigger a review, such as one that adds a district we don't have. We use them only "
        "once a civicpatch user approves them (<a href=#reviews>section 2</a>).</li>"
        "<li>A roster removes only people you listed before. People changes never remove anyone.</li>"
        "<li>A missing email, phone or page changes nothing.</li>"
        "<li>A future <code>time</code> counts as the time received.</li>"
        "<li>A record with no organization goes where that person already holds that office.</li>"
        "<li>We store every update as sent, including versions that lost. If we can't read one, we fix our "
        "side and reprocess it. You don't need to resend.</li>"
        "</ol>"
    )


def _people() -> str:
    return (
        "<ol class=rules>"
        "<li>A civicpatch user's edit stands until a user undoes it.</li>"
        "</ol>"
    )


def _questions(pairs: list[tuple[str, str]]) -> str:
    return "<dl>" + "".join(f"<dt><b>{q}</b></dt><dd>{a}</dd>" for q, a in pairs) + "</dl>"


def _security() -> str:
    return (
        "<ul>"
        "<li>We can undo any single update. If we stop trusting a publisher, we stop using its "
        "updates right away. Both need someone to notice the problem first.</li>"
        "<li>Someone who can change your feed (your GitHub account, for a feed with us, or your website) can "
        "publish updates as you. An update that adds posts we don't have, or puts new people beside holders "
        "who stay, triggers a review. Anything else is used until we undo it.</li>"
        "<li>A <code>human</code> update skips review. We allow it only for publishers whose feed people "
        "write by hand, and you should tell us at once if someone else could have changed your feed.</li>"
        "</ul>"
    )


def _examples() -> str:
    parts = [f"<h3>{html.escape(title)}</h3><p>{html.escape(note)}</p>"
             f"<pre class=payload>{html.escape(json.dumps(sample, indent=2))}</pre>" for title, note, sample in SAMPLES]
    lines = [json.dumps({key: value for key, value in sample.items() if key != "data"})[:-1] + ', "data": {...}}'
             for _, _, sample in SAMPLES[1:]]
    jsonl = "".join(f"<li><code>{html.escape(line)}</code></li>" for line in lines)
    return ("".join(parts) + "<h3>JSONL</h3><p>A JSONL file holds the same updates, one on each line, with no line "
            "breaks inside an update. Here are the last two examples, with their records left out.</p>"
            f"<ol class=jsonl>{jsonl}</ol>")


# The cases a publisher needs; the rest stay in scenarios.py as build tests.
SHOWN = [
    "Verified whole roster adds a person",
    "Verified whole roster omits Bob",
    "Change adds an email to Jane only",
    "Name variant: 'Jane A. Doe' in a verified whole roster",
    "Verified whole roster is empty (a publisher bug)",
    "A roster swaps two council members' districts",
    "A stolen key adds twenty made-up people",
    "A publisher corrects an email it got wrong",
    "A roster lists a second person in Jane's post while she stays",
    "Whole roster for an organization we can't match",
    "An id reused for different content",
    "An update without a dataschema",
    "Six verified partners notice Bob leaving at different times",
    "A civicpatch user removes Bob, then the next roster still lists him",
    "A review closes once newer data settles its post",
    "A people change about Bob leaves the review about Jane open",
    "A review nobody answers expires after 7 days",
    "Two publishers' reviews of the same post",
    "A person-checked roster moves Jane",
    "A person-checked update from a key without permission",
    "A human update without a person id is still used",
    "A newer scrape disagrees with a person-checked update",
    "Two person-checked updates disagree",
]
# A timeline helps only when more than two sources send.
TIMELINE_MIN_SOURCES = 3


def _picture(scenario: Scenario, result: Result) -> str:
    sent = _sent(scenario)
    before = run(scenario.steps[:-1], scenario_policy(scenario), ADAPTERS_V1).roster
    if len({s.publisher for s in sent}) >= TIMELINE_MIN_SOURCES:
        drawn = timeline(sent, anchor(scenario)) + _hint(scenario)
    else:
        drawn = dialogs_only(sent, anchor(scenario))
    return drawn + offices_table(before, result.roster)


# Each check that holds an update for a civicpatch user, and the cases below that show it.
REVIEW_CHECKS: list[tuple[str, list[str]]] = [
    ("It fills a post we don't have.", ["A stolen key adds twenty made-up people", "Verified whole roster adds a person"]),
    ("It adds someone to a post whose holder stays.", ["A roster lists a second person in Jane's post while she stays"]),
    ("It names an organization we can't match with certainty.", ["Whole roster for an organization we can't match"]),
    ("It moves someone to another post in the same organization.", ["A roster swaps two council members' districts"]),
    ("It drops more than half of an organization, and nobody replaces them.",
     ["Verified whole roster is empty (a publisher bug)"]),
    ("It changes someone's name.", []),
    ("It gives one role to two people where only one may hold it, such as two mayors.", []),
    ("It skips a district number.", []),
    ("It leaves an organization with nobody in it.", []),
]
NO_REVIEW: list[tuple[str, list[str]]] = [
    ("Someone leaves.", ["Verified whole roster omits Bob"]),
    ("A field changes, such as an email.", ["Change adds an email to Jane only"]),
    ("Several publishers report the same change at different times.",
     ["Six verified partners notice Bob leaving at different times"]),
]


CLOSES: list[tuple[str, list[str]]] = [
    ("Newer data already makes the change, or overrules it.", ["A review closes once newer data settles its post"]),
    ("A newer update from anyone triggers a review about the same post.", ["Two publishers' reviews of the same post"]),
    ("Nobody answers it within 7 days. If it is still true, the next update triggers it again.",
     ["A review nobody answers expires after 7 days"]),
    ("Newer data about other people doesn't close it.", ["A people change about Bob leaves the review about Jane open"]),
]


def _case_links(titles: list[str]) -> str:
    if not titles:
        return "<span class=muted>No case yet.</span>"
    return ", ".join(f"<a href=#{_slug(SHORT[t])}>{html.escape(SHORT[t])}</a>" for t in titles)


def _reviews() -> str:
    held = "".join(f"<li>{html.escape(check)}<br><small>Cases: {_case_links(cases)}</small></li>" for check, cases in REVIEW_CHECKS)
    passed = "".join(f"<li>{html.escape(check)}<br><small>Cases: {_case_links(cases)}</small></li>" for check, cases in NO_REVIEW)
    closes = "".join(f"<li>{html.escape(check)}<br><small>Cases: {_case_links(cases)}</small></li>" for check, cases in CLOSES)
    return (
        "<p>An update triggers a review if any of these is true. We use none of it until a civicpatch user "
        "approves it.</p>"
        f"<ul class=checks>{held}</ul><p>These don't trigger a review:</p><ul class=checks>{passed}</ul>"
        f"<p>An open review closes, unused, when:</p><ul class=checks>{closes}</ul>"
        "<p>The first time we read a place there is nothing to compare with, so only the checks that need no "
        "history apply.</p>"
    )


def _case(scenario: Scenario, result: Result) -> str:
    return (f"<article class='case case--story' id={anchor(scenario)}>{heading(scenario)}"
            f"<p>{html.escape(LESSONS[scenario.title].meaning)}</p>"
            f"{_picture(scenario, result)}{_story(scenario, result)}</article>")


# Shown under Known weaknesses: the bad-actor cases, and two where stale or out-of-date data wins.
WEAK_TITLES = [scenario.title for scenario in WEAKNESSES] + [
    "Stale data re-sent with today's date brings back someone who left",
    "Two verified publishers disagree, each sending in turn",
]


def _sections() -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str]], dict[str, list[tuple[Scenario, Result]]]]:
    rows = results()
    groups: dict[str, list[tuple[Scenario, Result]]] = {}
    failing: list[tuple[Scenario, Result]] = []
    for scenario, result, ok in rows:
        if not ok:
            failing.append((scenario, result))
        elif scenario.title in SHOWN:
            groups.setdefault(OUTCOME[scenario.title], []).append((scenario, result))
    by_title = {scenario.title: (scenario, result) for scenario, result, _ in rows}
    weaknesses = (
        "<p>These cases show what a mistaken or dishonest publisher can do today. The rules "
        "don't catch them. We can undo an update or revoke a key once someone sees the damage. We can't yet "
        "spot a publisher whose updates keep reversing others. Before shows the roster before the bad update, and After shows the damage.</p>"
        + "".join(_case(*by_title[title]) for title in WEAK_TITLES)
    )
    open_issues = _questions([
        ("What if a publisher stops sending?",
         "Nothing changes. Its last update stands until a newer change from anyone replaces it."),
        ("What about a term that starts in the future?",
         "<code>start_date</code> is only shown. Someone you send is added right away, so send them once "
         "they take office."),
        ("What if two people have the same name?",
         "We can't tell them apart yet. Two records with the same name in one place are one person to us, "
         "holding both offices. This is a known weakness (section 5)."),
    ]) + "".join(_case(s, r) for s, r in failing)
    copied = copied_part_one()
    # Examples are built from the samples, so they stay in code; the rest of Part I is copy/*.md.
    part_one = copied[:5] + [("examples", "6. Examples", _examples())] + copied[5:]
    part_two = [
        ("processing", "1. Rules", _processing()),
        ("reviews", "2. What triggers a review", _reviews()),
        ("people", "3. Edits by civicpatch users", _people()),
        ("security", "4. Undoing and safety", _security()),
        ("weaknesses", "5. Known weaknesses", weaknesses),
        ("open-issues", "6. Questions", open_issues),
    ]
    return part_one, part_two, groups


# A link or search landing inside a folded section opens it; focus is left where the browser puts it.
# The saved choice, else the system setting, before first paint, so the page never flashes the other theme.
THEME_FIRST_PAINT = ("document.documentElement.dataset.theme = localStorage.getItem('theme')"
                     " || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');")
THEME_TOGGLE = """{
  const root = document.documentElement, button = document.querySelector(".theme-toggle");
  const show = () => button.setAttribute("aria-pressed", String(root.dataset.theme === "dark"));
  button.addEventListener("click", () => {
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    localStorage.setItem("theme", root.dataset.theme);
    show();
  });
  show();
}"""

OPEN_TARGET = """<script>
function openTarget() {
  const target = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
  for (let node = target; node; node = node.parentElement) if (node.tagName === "DETAILS") node.open = true;
  if (target) target.scrollIntoView();
}
addEventListener("hashchange", openTarget);
addEventListener("DOMContentLoaded", openTarget);
</script>"""


def _folded(sid: str, name: str, content: str) -> str:
    return f"<details id={sid}><summary><h2>{html.escape(name)}</h2></summary>{content}</details>"


def render_document() -> str:
    part_one, part_two, groups = _sections()
    appendix = "".join(
        f"<h3 id={_slug(name)}>7.{i} {html.escape(name)} ({len(cases)})</h3>" + "".join(_case(s, r) for s, r in cases)
        for i, (name, cases) in enumerate(groups.items(), 1))
    cases = ("<p>Each case has a table of who held each office before and after. Cases with more than two "
             "sources also have a timeline, with a row for each source and a mark for each update. Open Step by "
             f"step to see the JSON of each update.</p>{LEGEND}{appendix}"
             "<p class=muted>These cases come from a simulation of the rules above.</p>")
    part_two = part_two + [("cases", "7. Cases", cases)]
    toc_one = "".join(f"<li><a href=#{sid}>{html.escape(name)}</a></li>" for sid, name, _ in part_one)
    toc_two = "".join(f"<li><a href=#{sid}>{html.escape(name)}</a></li>" for sid, name, _ in part_two)
    body_one = "".join(f"<h2 id={sid}>{html.escape(name)}</h2>{content}" for sid, name, content in part_one)
    body_two = "".join(_folded(sid, name, content) for sid, name, content in part_two)
    links = "".join(f"<link rel=stylesheet href=css/{name}.css>" for name in APP_CSS)
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width, initial-scale=1'>"
        "<title>civicpatch roster updates</title>"
        f"<script>{THEME_FIRST_PAINT}</script>"
        f"{links}<style>{STYLE}{DOCUMENT_STYLE}</style>{OPEN_TARGET}</head><body><main class='sim document'>"
        "<button type=button class=theme-toggle aria-pressed=false>Dark mode</button>"
        "<h1 id=top>civicpatch roster updates</h1>"
        f"<p class=meta>Working document, last updated {DATE}. Open for comment.</p>"
        "<p>Part I is everything you need to send us updates. Part II explains what we do with them; open "
        "any section to read it.</p>"
        "<h2 id=contents>Contents</h2>"
        f"<p><b><a href=#part-one>Part I. For publishers: sending updatings</a></b></p><ol class=toc-list>{toc_one}</ol>"
        f"<p><b><a href=#part-two>Part II. For consumers: how to use (& update scenarios)</a></b></p><ol class=toc-list>{toc_two}</ol>"
        f"<h2 id=part-one class=part>Part I. For publishers: sending updatings</h2>{body_one}"
        "<h2 id=part-two class=part>Part II. For consumers: how to use (& update scenarios)</h2>"
        "<p>This part can change without changing what you send. A civicpatch user is a person signed in to "
        f"civicpatch who can edit rosters.</p>{body_two}"
        f"</main><a class=to-top href=#top>Top</a><script>{THEME_TOGGLE}</script></body></html>"
    )


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")
