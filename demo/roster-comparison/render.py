"""The page, from comparisons already decided. Pure: plain data in, HTML out.

Escaping happens in one place: every function here takes plain text and escapes it as it writes it. Only the
helpers that build markup (`a`, `sr`, `dash`) return HTML, and their callers splice it in unescaped.
"""

from dataclasses import dataclass
from html import escape
from urllib.parse import urlsplit

from feed.package import Credit
from model import FIELDS, Cell, Field, FieldRow, PersonRow, PlaceComparison, Problem, Publisher, Record

Extra = dict[Publisher, dict[Field, int]]

Html = str


@dataclass(frozen=True)
class Links:
    """Where the page links out, beside what the publishers sent."""
    website_by_ocdid: dict[str, str]
    jurisdictional_page_by_ocdid: dict[str, str]


def a(url: str, inner: Html) -> Html:
    """A link only to a web page: any other scheme a publisher sent is left out."""
    return f'<a href="{escape(url)}" rel="noopener noreferrer">{inner}</a>' if url.startswith(("https://", "http://")) else ""


def sr(text: str) -> Html:
    """Text a screen reader says and the page doesn't show."""
    return f'<span class="sr">{escape(text)}</span>'


def dash(cls: str, says: str) -> Html:
    return f'<span class="{cls}"><span aria-hidden="true">—</span>{sr(says)}</span>'


NO_DATA = dash("noroster", "no data")
NOT_OFFERED = dash("lack", "not offered")


def scroll(caption: str, table: Html) -> Html:
    """A table that scrolls sideways when the screen is narrower than it: a named, focusable region, so keyboard
    users can scroll it too."""
    return f'<div class="scroll" role="region" aria-label="{escape(caption)}" tabindex="0">{table}</div>'


def cell_links(r: Record, sources: dict[str, int]) -> list[Html]:
    """The record's source, numbered per place (1 1 1 when publishers cite the same page)."""
    number = sources.get(r.source_url)
    found = a(r.source_url, sr("source ") + str(number)) if number else ""
    return [found] if found else []


def td(c: Cell, org: str, sources: dict[str, int]) -> Html:
    if c.state == "noroster":
        return f'<td class="noroster">{NO_DATA}</td>'
    if c.record is None:
        return f'<td class="{c.state}">{"n/a" if c.state == "untracked" else "missing"}</td>'
    shown = escape(c.text)
    links = cell_links(c.record, sources)
    if links:
        shown += '<br><small class="links">' + " ".join(links) + "</small>"
    if c.record.organization_name and c.record.organization_name != org:
        shown += f'<br><small class="note">{escape(c.record.organization_name)}</small>'
    if c.state == "differs":
        shown += sr(" (differs)")
    return f'<td class="{c.state}">{shown}</td>'


PlacePages = dict[Publisher, str]  # a publisher's own page for the place: its column header links there


def civicpatch_page(ocdid: str) -> str:
    """civicpatch.org serves a jurisdiction's page at its ocd-jurisdiction id."""
    return f"https://civicpatch.org/{ocdid}"


def named(publisher: Publisher, pages: PlacePages, text: str = "") -> Html:
    shown = escape(text or publisher)
    return a(pages.get(publisher, ""), shown) or shown


def head_row(publishers: tuple[Publisher, ...], pages: PlacePages) -> Html:
    return "".join(f'<th scope="col">{named(p, pages)}</th>' for p in publishers)


def person_table(caption: str, rows: list[PersonRow], cmp: PlaceComparison, pages: PlacePages) -> Html:
    if not rows:
        return '<p class="note">None.</p>'
    orgs = [cmp.orgs[p] for p in cmp.publishers]
    org_row = "".join(f'<td class="note">{escape(name) or NO_DATA}</td>' for name in orgs)
    body = "".join(
        f'<tr><th scope="row">{escape(r.name)}</th>'
        + "".join(td(c, org, cmp.sources) for c, org in zip(r.cells, orgs)) + "</tr>"
        for r in rows)
    return scroll(caption, f'<table><caption class="sr">{escape(caption)}</caption>'
                  f'<thead><tr><th scope="col">Person</th>{head_row(cmp.publishers, pages)}</tr>'
                  f'<tr class="org"><th scope="row">Org</th>{org_row}</tr></thead><tbody>{body}</tbody></table>')


def share(field: Field, records: list[Record], offers: frozenset[Field], covered: bool) -> Html:
    if not covered:
        return NO_DATA
    if field not in offers:
        return NOT_OFFERED
    return f"{round(100 * sum(1 for s in records if getattr(s, field)) / len(records))}%"


def plus(n: int) -> Html:
    return f' <small class="extra">+{n}</small>{sr(" only here")}' if n else ""


def field_table(caption: str, feeds: dict[Publisher, list[Record]], offers: dict[Publisher, frozenset[Field]],
                covered: dict[Publisher, bool], extra: Extra, extra_people: dict[Publisher, int],
                pages: PlacePages) -> Html:
    def people(p: Publisher) -> str:
        n = len(feeds.get(p, []))
        return f"{p} ({n} {'person' if n == 1 else 'people'})"

    def cell(f: Field, p: Publisher) -> Html:
        value = share(f, feeds.get(p, []), offers[p], covered[p])
        more = plus(extra[p].get(f, 0)) if covered[p] else ""
        return f'<td class="{"lack" if value in (NOT_OFFERED, "0%") else ""}">{value}{more}</td>'

    head = "".join(f'<th scope="col">{named(p, pages, people(p))}{plus(extra_people[p])}</th>'
                   for p in feeds)
    body = "".join(f'<tr><th scope="row">{f}</th>{"".join(cell(f, p) for p in feeds)}</tr>' for f in FIELDS)
    return scroll(caption, f'<table><caption class="sr">{escape(caption)}</caption>'
                  f'<thead><tr><th scope="col">Field</th>{head}</tr></thead><tbody>{body}</tbody></table>')


def shown_value(field: Field, value: str) -> Html:
    if field == "image":
        # Loaded straight from the publisher, lazily and without a referrer; the alt text shows if it fails.
        return a(value, f'<img class="thumb" src="{escape(value)}" alt="image" loading="lazy" '
                        'referrerpolicy="no-referrer">')
    if field in ("url", "source_url"):
        return a(value, escape(urlsplit(value).netloc or value)) or escape(value)
    return escape(value)


def field_cell(row: FieldRow, i: int) -> Html:
    state, value = row.states[i], row.values[i]
    if state == "absent":
        return '<td class="untracked"></td>'
    if state == "empty":
        return f'<td>{dash("untracked", "none")}</td>'
    if state == "never":
        return f'<td class="lack">{NOT_OFFERED}</td>'
    mark = {"differs": sr(" (differs)"), "extra": sr(" (only here)")}.get(state, "")
    return f'<td class="{state}">{shown_value(row.field, value)}{mark}</td>'


def all_fields(caption: str, rows: list[PersonRow], publishers: tuple[Publisher, ...], pages: PlacePages) -> Html:
    """Each person's fields side by side: one row per field any publisher fills."""
    body = "".join(
        "".join(f'<tr>{f"""<th scope="rowgroup" rowspan="{len(r.fields)}">{escape(r.name)}</th>""" if j == 0 else ""}'
                f'<th scope="row" class="note">{fr.field}</th>'
                + "".join(field_cell(fr, i) for i in range(len(publishers))) + "</tr>"
                for j, fr in enumerate(r.fields))
        for r in rows if r.fields)
    if not body:
        return '<p class="note">None.</p>'
    return scroll(caption, f'<table class="fields"><caption class="sr">{escape(caption)}</caption>'
                  f'<thead><tr><th scope="col">Person</th><th scope="col">Field</th>{head_row(publishers, pages)}</tr></thead>'
                  f'<tbody>{body}</tbody></table>')


def sections(key: str, parts: list[tuple[str, str, Html]]) -> Html:
    """Every part under its own heading, with a jump list to each at the top. parts: (slug, title, body)."""
    jumps = "".join(f'<li><a href="#s{key}-{slug}">{escape(title)}</a></li>' for slug, title, _ in parts)
    bodies = "".join(f'<section id="s{key}-{slug}" aria-labelledby="s{key}-{slug}-h">'
                     f'<h4 id="s{key}-{slug}-h">{escape(title)}</h4>{body}</section>' for slug, title, body in parts)
    return f'<nav class="jump" aria-label="Sections"><ul>{jumps}</ul></nav>{bodies}'


def match_text(cmp: PlaceComparison) -> Html:
    if cmp.match is None:
        return '<span class="pct low">n/a: fewer than 2 publishers have data</span>'
    of = "" if cmp.compared == len(cmp.publishers) else f" ({cmp.compared} of {len(cmp.publishers)} publishers)"
    return f'<span class="pct{"" if cmp.match == 100 else " low"}">{cmp.match}% match{of}</span>'


def detail(cmp: PlaceComparison, offers: dict[Publisher, frozenset[Field]], links: Links) -> Html:
    ocdid, name = cmp.place["ocdid"], cmp.place["name"]
    key = escape(ocdid)
    differ, agree = [r for r in cmp.rows if not r.agreed], [r for r in cmp.rows if r.agreed]
    counts = ", ".join(f"{p} {len(cmp.feeds[p]) if cmp.covered[p] else '—'}" for p in cmp.publishers)
    more = ", ".join(f"{p} {cmp.extra_people[p] if cmp.covered[p] else '—'}" for p in cmp.publishers)
    extras = ", ".join(f"{p} {sum(cmp.extra[p].values()) if cmp.covered[p] else '—'}" for p in cmp.publishers)
    sites = a(links.website_by_ocdid.get(ocdid, ""), "website")
    pages: PlacePages = {"civicpatch": civicpatch_page(cmp.place["ocdid"]),
                         "jurisdictional": links.jurisdictional_page_by_ocdid.get(ocdid, "")}

    def table(title: str, rows: list[PersonRow]) -> Html:
        return person_table(f"{name}: {title}", rows, cmp, pages)

    return (f'<section class="detail" id="{key}" aria-labelledby="{key}-name">'
            f'<h3 id="{key}-name">{escape(name)} <span class="site">{sites}</span> {match_text(cmp)}</h3>'
            f'<p class="note">People listed: {escape(counts)}<br>Extra people: {escape(more)}<br>Extra values: {escape(extras)}</p>'
            + sections(key, [("differ", f"Differ ({len(differ)})", table("differ", differ)),
                           ("agree", f"Agree ({len(agree)})", table("agree", agree)),
                           ("all", "All fields", all_fields(f"{name}: all fields", list(cmp.rows), cmp.publishers, pages)),
                           ("fields", "Fields filled", field_table(f"{name}: fields filled", cmp.feeds, offers,
                                                                   cmp.covered, cmp.extra, cmp.extra_people, pages))])
            + "</section>")


def nav_item(cmp: PlaceComparison) -> Html:
    pct = "n/a" if cmp.match is None else f"{cmp.match}%"
    return (f'<li><a href="#{escape(cmp.place["ocdid"])}"><span>{escape(cmp.place["name"])}</span>'
            f'<span class="pct{"" if cmp.match == 100 else " low"}">{pct}</span></a></li>')


LEGEND = ('<ul class="legend note"><li><span class="swatch"></span> differs</li>'
          '<li><span class="lack">—</span> never offered</li><li><span class="untracked">—</span> left blank for this person</li>'
          '<li><span class="noroster">—</span> no data</li>'
          '<li>n/a publisher never uses this label anywhere in the state</li>'
          '<li><small class="extra">+n</small> only this publisher has them</li>'
          "<li>match: share of people every publisher agrees on</li></ul>")


def credits(by_publisher: dict[Publisher, Credit]) -> Html:
    """Where the data came from, in the words ODbL asks for; a feed that states no license says so."""
    def line(c: Credit) -> Html:
        site = a(c.homepage, escape(c.homepage)) or escape(c.homepage)
        terms = (f"made available under the {a(c.license_url, escape(c.license_name)) or escape(c.license_name)}"
                 if c.license_name else "license not stated")
        return f"<li>Contains information from {escape(c.title)} ({site}), {terms}.</li>"

    return f'<footer class="note"><h2>Sources</h2><ul>{"".join(line(c) for c in by_publisher.values())}</ul></footer>'


def left_out_table(problems: list[Problem] | None) -> Html:
    if problems is None:
        return '<p class="note">Not recorded: run <code>mise run feeds</code>, then build the page again.</p>'
    if not problems:
        return '<p class="note">Nothing was left out.</p>'
    rows = "".join(f'<tr><th scope="row">{escape(p.place)}</th><td>{escape(p.publisher)}</td><td>{escape(p.what)}</td></tr>'
                   for p in problems)
    return scroll("Left out", '<table class="left-out"><caption class="sr">Rows and values left out, and why</caption>'
                  '<thead><tr><th scope="col">Place</th><th scope="col">Publisher</th><th scope="col">What, and why</th>'
                  f"</tr></thead><tbody>{rows}</tbody></table>")


def page(comparisons: list[PlaceComparison], offers: dict[Publisher, frozenset[Field]], links: Links,
         sources: dict[Publisher, Credit], problems: list[Problem] | None, css: str, js: str) -> Html:
    """One self-contained file: the style and script are inlined, so the page is the only thing committed."""
    ordered = sorted(comparisons, key=lambda c: -1 if c.match is None else c.match)  # worst first
    publishers = list(dict.fromkeys(p for c in comparisons for p in c.publishers))
    extra: Extra = {p: {f: sum(c.extra[p][f] for c in comparisons) for f in FIELDS if f != "label"} for p in publishers}
    everyone: dict[Publisher, list[Record]] = {p: [s for c in comparisons for s in c.feeds.get(p, [])] for p in publishers}
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Roster comparison: California sample</title><style>{css}</style></head><body>
<header><h1>Roster comparison: CA sample</h1>
{LEGEND}</header>
<main>
<details class="overview"><summary><h2>Fields filled, all places</h2></summary>{field_table("Fields filled, all places", everyone, offers,
                                                                  {p: bool(everyone[p]) for p in publishers}, extra,
                                                                  {p: sum(c.extra_people[p] for c in comparisons)
                                                                   for p in publishers}, {})}</details>
<h2 class="part">By place</h2>
<div class="layout">
<nav class="places" aria-label="Places, lowest match first"><ul>{"".join(nav_item(c) for c in ordered)}</ul></nav>
<div class="details">{"".join(detail(c, offers, links) for c in ordered)}</div>
</div>
<h2 class="part">Left out ({len(problems or [])})</h2>
{left_out_table(problems)}
</main>
{credits(sources)}
<script>{js}</script>
</body></html>
"""
