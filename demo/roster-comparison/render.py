"""The page, from comparisons already decided. Pure: plain data in, HTML out.

Escaping happens in one place: every function here takes plain text and escapes it as it writes it. Only the
helpers that build markup (`a`, `sr`, `dash`) return HTML, and their callers splice it in unescaped.
"""

from dataclasses import dataclass
from html import escape
from urllib.parse import urlsplit

from compare import source_urls
from model import Cell, Field, FieldRow, Held, PersonRow, PlaceComparison, Problem, Publisher, Unfetched, Vacancy, Value
from publishers.about import About
from schema_table import MODELS, Filled, Key, Origin, grouped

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
NOT_FETCHED = '<span class="untracked">not fetched</span>'

COLLECTED = {"human_researched": "Person", "ai_generated": "AI", "programmatically_generated": "Program",
             "unknown": "Not stated", "": "Not stated"}


def mark(collected: str) -> Html:
    cls = "mark" if COLLECTED.get(collected) != "Not stated" else "mark unstated"
    return f'<span class="{cls}">{sr("collected by: ")}{escape(COLLECTED.get(collected, collected))}</span>'


def scroll(caption: str, table: Html) -> Html:
    """A table that scrolls sideways when the screen is narrower than it: a named, focusable region, so keyboard
    users can scroll it too."""
    return f'<div class="scroll" role="region" aria-label="{escape(caption)}" tabindex="0">{table}</div>'


def cell_links(held: Held, sources: dict[str, int]) -> list[Html]:
    said = {str(s.source_url): str(getattr(s.source_type, "value", s.source_type))
            for s in held.membership.sourcing.sources.values()}
    return [link + (mark(said[url]) if COLLECTED.get(said[url]) != "Not stated" else "") for url in source_urls(held)
            if (link := a(url, sr("source ") + str(sources[url])))]


def notes(held: Held, org: str) -> list[str]:
    return [note for note in (
        "leadership post" if held.post and held.post.concurrent else "",
        held.organization.name if held.organization.name != org else "") if note]


BLANK: dict[str, Html] = {"noroster": NO_DATA, "none": dash("untracked", "no such membership"), "missing": "missing",
                          "untracked": "n/a"}


def td(c: Cell, org: str, sources: dict[str, int]) -> Html:
    if c.held is None:
        return f'<td class="{c.state}">{BLANK[c.state]}</td>'
    shown = escape(c.title) + {"differs": sr(" (differs)"), "extra": sr(" (only here)")}.get(c.state, "")
    if links := cell_links(c.held, sources):
        shown += '<br><small class="links">' + " ".join(links) + "</small>"
    shown += "".join(f'<br><small class="note">{escape(note)}</small>' for note in notes(c.held, org))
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


def person_rows(r: PersonRow, cmp: PlaceComparison) -> Html:
    orgs = [cmp.orgs[p] for p in cmp.publishers]
    found = [("title (derived)", "".join(td(c, org, cmp.sources) for c, org in zip(line, orgs))) for line in r.lines]
    if district := r.district:
        found.append(("district (derived)", "".join(field_cell(district, i) for i in range(len(orgs)))))
    name = f'<th scope="rowgroup" rowspan="{len(found)}">{escape(r.name)}</th>'
    return "".join(f'<tr>{name if i == 0 else ""}<th scope="row" class="note">{what}</th>{cells}</tr>'
                   for i, (what, cells) in enumerate(found))


def person_table(caption: str, listed: list[PersonRow], cmp: PlaceComparison, pages: PlacePages) -> Html:
    if not listed:
        return '<p class="note">None.</p>'
    org_row = "".join(f'<td class="note">{escape(cmp.orgs[p]) or NO_DATA}</td>' for p in cmp.publishers)
    return scroll(caption, f'<table class="people"><caption class="sr">{escape(caption)}</caption>'
                  f'<thead><tr><th scope="col">Person</th><th scope="col">{sr("What")}</th>'
                  f'{head_row(cmp.publishers, pages)}</tr>'
                  f'<tr class="org"><th scope="row" colspan="2">Org</th>{org_row}</tr></thead>'
                  f'<tbody>{"".join(person_rows(r, cmp) for r in listed)}</tbody></table>')


@dataclass(frozen=True)
class Overview:
    filled: Filled
    collected: dict[str, int]
    unfetched: Unfetched | None
    extra: dict[Field, int]
    extra_people: int


def plus(n: int) -> Html:
    return f' <small class="extra">+{n}</small>{sr(" only here")}' if n else ""


def share(key: Key, o: Overview) -> Html:
    total, n = o.filled.records.get(key[0], 0), o.filled.fields.get(key, 0)
    if not total:
        return NO_DATA
    shown = f"{round(100 * n / total) or '&lt;1'}%" if n else NOT_OFFERED
    never = o.unfetched
    if never and never.people and ".".join(key) in never.fields:
        return f'{shown} <small class="note">{len(never.people)} not fetched</small>'
    return shown


GROUPS: dict[Origin, str] = {
    "all": "Every publisher fills it", "some": "Only some publishers fill it",
    "ours": "Added by us, not in civic_schemas", "publisher": "Only a publisher has it, kept in metadata"}


def field_name(name: str) -> Html:
    return escape(name).replace(".", ".<wbr>").replace("_", "_<wbr>")


def schema_table(caption: str, by_publisher: dict[Publisher, Overview]) -> Html:
    overviews = list(by_publisher.values())
    groups = grouped([o.filled for o in overviews])
    yes, no = f'<td>✓{sr(" in civic_schemas")}</td>', f'<td>{dash("untracked", "not in civic_schemas")}</td>'

    def cell(key: Key, o: Overview) -> Html:
        shown, extra = share(key, o), {str(field): n for field, n in o.extra.items()}
        return f'<td class="{"lack" if NOT_OFFERED in shown else ""}">{shown}{plus(extra.get(".".join(key), 0))}</td>'

    def group(title: str) -> Html:
        return f'<tr class="group"><th scope="colgroup" colspan="{len(overviews) + 2}">{escape(title)}</th></tr>'

    def counts(record: str) -> Html:
        cells = "".join(f"<td>{o.filled.records.get(record, 0)}{plus(o.extra_people) if record == 'Person' else ''}</td>"
                        for o in overviews)
        return f'<tr><th scope="row">{record}</th>{cells}{yes}</tr>'

    body = group("Records in each file") + "".join(map(counts, MODELS))
    for origin, title in GROUPS.items():
        if groups[origin]:
            body += group(title) + "".join(
                f'<tr><th scope="row">{field_name(".".join(key))}</th>{"".join(cell(key, o) for o in overviews)}'
                f'{yes if origin in ("all", "some") else no}</tr>' for key in groups[origin])
    ways = "".join("<td>" + ("<br>".join(f"{mark(way)} {n}" for way, n in o.collected.items()) or NO_DATA) + "</td>"
                   for o in overviews)
    body += (group("How sources were gathered (we assume AI for now)")
             + f'<tr><th scope="row">{field_name("Source.source_type")}</th>{ways}{yes}</tr>')
    head = "".join(f'<th scope="col">{escape(p)}</th>' for p in (*by_publisher, "civic_schemas"))
    unused = "".join(f"<li>{escape('.'.join(key))}</li>" for key in groups["schema"])
    return scroll(caption, f'<table><caption class="sr">{escape(caption)}</caption>'
                  f'<thead><tr><th scope="col">Field</th>{head}</tr></thead><tbody>{body}</tbody></table>') + (
        f'<details class="unused"><summary>Only in civic_schemas: {len(groups["schema"])} fields no publisher fills'
        f"</summary><ul>{unused}</ul></details>")


def shown_value(field: str, value: Value) -> Html:
    if field == "Person.image":
        # Loaded straight from the publisher, lazily and without a referrer; the alt text shows if it fails.
        return a(value.url, f'<img class="thumb" src="{escape(value.url)}" alt="image" loading="lazy" '
                            'referrerpolicy="no-referrer">')
    if field == "Person.links":
        return a(value.url, escape(urlsplit(value.url).netloc or value.url)) or escape(value.text)
    shown = a(value.url, escape(value.text)) or escape(value.text)
    if field.endswith((".sourcing", ".reviews")):
        shown += f" {mark(value.collected)}"
    return shown + (f' <small class="note">{escape(value.note)}</small>' if value.note else "")


def field_cell(row: FieldRow, i: int) -> Html:
    state, found = row.states[i], row.values[i]
    if state == "absent":
        return '<td class="untracked"></td>'
    if found:
        said = {"differs": sr(" (differs)"), "extra": sr(" (only here)")}.get(state, "")
        return f'<td class="{state}">{"<br>".join(shown_value(row.field, v) for v in found)}{said}</td>'
    if state == "unfetched":
        return f"<td>{NOT_FETCHED}</td>"
    return f'<td class="lack">{NOT_OFFERED}</td>' if state == "never" else f'<td>{dash("untracked", "none")}</td>'


def all_fields(caption: str, listed: list[PersonRow], publishers: tuple[Publisher, ...], pages: PlacePages) -> Html:
    """Each person's fields side by side: one row per field any publisher fills."""
    body = "".join(
        "".join(f'<tr>{f"""<th scope="rowgroup" rowspan="{len(r.fields)}">{escape(r.name)}</th>""" if j == 0 else ""}'
                f'<th scope="row" class="note">{field_name(fr.name)}</th>'
                + "".join(field_cell(fr, i) for i in range(len(publishers))) + "</tr>"
                for j, fr in enumerate(r.fields))
        for r in listed if r.fields)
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


def vacant(vacancies: tuple[Vacancy, ...]) -> Html:
    if not vacancies:
        return ""
    said = "; ".join(f"{v.publisher}: {v.label}{f' ×{v.count}' if v.count > 1 else ''} ({v.organization_name})" for v in vacancies)
    return f"<br>Vacant posts: {escape(said)}"


def detail(cmp: PlaceComparison, links: Links) -> Html:
    ocdid, name = cmp.place["ocdid"], cmp.place["name"]
    key = escape(ocdid)
    differ, agree = [r for r in cmp.rows if not r.agreed], [r for r in cmp.rows if r.agreed]

    def each(count: dict[Publisher, int]) -> str:
        return ", ".join(f"{p} {count[p] if cmp.covered[p] else '—'}" for p in cmp.publishers)

    counts = each({p: len(listed) for p, listed in cmp.officials.items()})
    extras = each({p: sum(found.values()) for p, found in cmp.extra.items()})
    sites = a(links.website_by_ocdid.get(ocdid, ""), "website")
    pages: PlacePages = {"civicpatch": civicpatch_page(ocdid),
                         "jurisdictional": links.jurisdictional_page_by_ocdid.get(ocdid, "")}

    def table(title: str, listed: list[PersonRow]) -> Html:
        return person_table(f"{name}: {title}", listed, cmp, pages)

    return (f'<section class="detail" id="{key}" aria-labelledby="{key}-name">'
            f'<h3 id="{key}-name">{escape(name)} <span class="site">{sites}</span> {match_text(cmp)}</h3>'
            f'<p class="note">People listed: {escape(counts)}<br>Extra people: {escape(each(cmp.extra_people))}'
            f"<br>Extra values: {escape(extras)}{vacant(cmp.vacancies)}</p>"
            + sections(key, [("differ", f"Differ ({len(differ)})", table("differ", differ)),
                           ("agree", f"Agree ({len(agree)})", table("agree", agree)),
                           ("all", "All fields", all_fields(f"{name}: all fields", list(cmp.rows), cmp.publishers, pages))])
            + "</section>")


def nav_item(cmp: PlaceComparison) -> Html:
    pct = "n/a" if cmp.match is None else f"{cmp.match}%"
    return (f'<li><a href="#{escape(cmp.place["ocdid"])}"><span>{escape(cmp.place["name"])}</span>'
            f'<span class="pct{"" if cmp.match == 100 else " low"}">{pct}</span></a></li>')


LEGEND = ('<ul class="legend note"><li><span class="swatch"></span> differs</li>'
          '<li><span class="lack">—</span> never offered</li><li><span class="untracked">—</span> left blank for this person</li>'
          '<li><span class="noroster">—</span> no data</li><li>not fetched: we never asked that source for it</li>'
          '<li>derived: worked out from the label and post, not a field of its own</li>'
          '<li>n/a publisher never uses this title anywhere in the state</li>'
          '<li><small class="extra">+n</small> only this publisher has them</li>'
          f'<li>{mark("human_researched")} {mark("ai_generated")} {mark("programmatically_generated")} {mark("unknown")} '
          "how a source was gathered; for now we assume AI for all</li>"
          "<li>match: share of people every publisher agrees on, by title and district; a membership only one publisher "
          "lists isn't a difference</li></ul>")


def credits(by_publisher: dict[Publisher, About], downloads: dict[Publisher, list[str]]) -> Html:
    def line(publisher: Publisher, c: About) -> Html:
        site = a(c.homepage, escape(c.homepage)) or escape(c.homepage)
        terms = (f"made available under the {a(c.license_url, escape(c.license_name)) or escape(c.license_name)}"
                 if c.license_name else "license not stated")
        files = ", ".join(f'<a href="{escape(path)}" download>{escape(path.rsplit("/", 1)[-1])}</a>'
                          for path in downloads.get(publisher, []))
        return (f"<li>Contains information from {escape(c.title)} ({site}), {terms}."
                f'{f" Download its records (JSON Lines): {files}" if files else ""}</li>')

    return f'<footer class="note" id="sources"><h2>Sources</h2><ul>{"".join(line(p, c) for p, c in by_publisher.items())}</ul></footer>'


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


def page(comparisons: list[PlaceComparison], overviews: dict[Publisher, Overview], links: Links,
         sources: dict[Publisher, About], problems: list[Problem] | None, css: str, js: str,
         downloads: dict[Publisher, list[str]]) -> Html:
    """One self-contained file: the style and script are inlined, so the page is the only thing committed."""
    ordered = sorted(comparisons, key=lambda c: -1 if c.match is None else c.match)  # worst first
    caption = "Fields each publisher fills, all places"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Roster comparison: California sample</title><style>{css}</style></head><body>
<header><h1>Roster comparison: CA sample</h1>
<p><a href="#sources">Jump to sources</a></p>
{LEGEND}</header>
<main>
<details class="overview"><summary><h2>{caption}</h2></summary>{schema_table(caption, overviews)}</details>
<h2 class="part">By place</h2>
<div class="layout">
<nav class="places" aria-label="Places, lowest match first"><ul>{"".join(nav_item(c) for c in ordered)}</ul></nav>
<div class="details">{"".join(detail(c, links) for c in ordered)}</div>
</div>
<h2 class="part">Left out ({len(problems or [])})</h2>
{left_out_table(problems)}
</main>
{credits(sources, downloads)}
<script>{js}</script>
</body></html>
"""
