"""Pictures for one scenario: a timeline of who sent what, and the offices before and after."""

import html
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from model import SCRAPE, Person, Roster

# Day labels narrower than this apart would overlap at the timeline's font size.
MIN_LABEL_GAP = 34

STATUS_STYLE = {
    "accepted": ("used", "fill: var(--success)"),
    "flagged": ("held", "fill: var(--warning)"),
    "duplicate": ("ignored", "fill: none; stroke: var(--text-muted); stroke-width: 2"),
    "ignored": ("ignored", "fill: none; stroke: var(--text-muted); stroke-width: 2"),
    "refused": ("refused", "fill: none; stroke: var(--danger); stroke-width: 2"),
    "person": ("civicpatch user edit", "fill: var(--text)"),
}


# The simulation counts days; the page shows them as dates from this one.
DAY_ZERO = date(2026, 11, 30)


def day_date(day: int) -> date:
    return DAY_ZERO + timedelta(days=day)


def day_words(day: int) -> str:
    return f"{day_date(day):%b} {day_date(day).day}"


@dataclass(frozen=True)
class Sent:
    publisher: str
    day: int
    whole: bool
    status: str
    payload: str = ""
    step: int = 0


def _who(publisher: str) -> str:
    return "civicpatch" if publisher == SCRAPE else publisher


def _dialog(dialog_id: str, title: str, payload: str) -> str:
    """The app's civ-modal markup, so its modal styles apply; a click on the backdrop closes it."""
    return (f"<dialog id={dialog_id} autofocus class=modal--wide aria-label='{html.escape(title)}' "
            f"onclick='if (event.target === this) this.close()'><article><header><h2>{html.escape(title)}</h2>"
            f"<button type=button class=modal__cancel onclick=\"this.closest('dialog').close()\">close</button>"
            f"</header><section><pre class=payload>{html.escape(payload)}</pre></section></article></dialog>")


def timeline(sent: list[Sent], prefix: str) -> str:
    if not sent:
        return ""
    lanes = list(dict.fromkeys(s.publisher for s in sent))
    first, last = min(s.day for s in sent), max(s.day for s in sent)
    span = max(last - first, 1)
    width, left, lane = 360, 104, 26
    axis_y = 20 + lane * (len(lanes) - 1) + 24

    def x(day: int) -> float:
        return left + 20 + (day - first) / span * (width - left - 50)

    parts: list[str] = []
    dialogs: list[str] = []
    for i, publisher in enumerate(lanes):
        y = 20 + i * lane
        parts.append(f"<text x=0 y={y + 4} class=lane>{html.escape(_who(publisher))}</text>")
        parts.append(f"<line x1={left} x2={width - 10} y1={y} y2={y} class=rail />")
    for s in sent:
        y = 20 + lanes.index(s.publisher) * lane
        word, style = STATUS_STYLE.get(s.status, ("", ""))
        label = f"{_who(s.publisher)}, {day_words(s.day)}, {'organization roster' if s.whole else 'change'}, {word}"
        if s.status == "person":
            cx = x(s.day)
            shape = f"<polygon points='{cx:.0f},{y - 7} {cx + 7:.0f},{y} {cx:.0f},{y + 7} {cx - 7:.0f},{y}' style='{style}'/>"
            label = f"{_who(s.publisher)}, {day_words(s.day)}, {word}"
        else:
            shape = (f"<rect x={x(s.day) - 6:.0f} y={y - 6} width=12 height=12 rx=2 style='{style}'/>" if s.whole
                   else f"<circle cx={x(s.day):.0f} cy={y} r=6 style='{style}'/>")
        if not s.payload:
            parts.append(f"<g><title>{html.escape(label)}</title>{shape}</g>")
            continue
        dialog_id = f"{prefix}-{s.step}"
        dialogs.append(_dialog(dialog_id, label, s.payload))
        parts.append(f"<a href='#{dialog_id}' class=mark aria-label='{html.escape(label)}, show JSON' "
                     f"onclick=\"document.getElementById('{dialog_id}').showModal(); return false\">"
                     f"<title>{html.escape(label)}, click for JSON</title>{shape}</a>")
    parts.append(_axis(sorted({s.day for s in sent}), x, axis_y, left, width))
    return (f"<svg class=timeline viewBox='0 0 {width} {axis_y + 8}' role=group "
            f"aria-label='Timeline of updates sent'>{''.join(parts)}</svg>{''.join(dialogs)}")


def dialogs_only(sent: list[Sent], prefix: str) -> str:
    """The JSON dialogs the Step by step buttons open, for a case drawn without a timeline."""
    return "".join(_dialog(f"{prefix}-{s.step}", f"{_who(s.publisher)}, {day_words(s.day)}", s.payload)
                   for s in sent if s.payload)


def _axis(days: list[int], x: Callable[[int], float], y: int, left: int, width: int) -> str:
    """One label per day along the bottom, skipping any that would collide with the last one drawn."""
    parts = [f"<line x1={left} x2={width - 10} y1={y - 12} y2={y - 12} class=rail />"]
    last_x = -100.0
    for day in days:
        if x(day) - last_x < MIN_LABEL_GAP:
            continue
        last_x = x(day)
        parts.append(f"<text x={last_x:.0f} y={y} class=day text-anchor=middle>{day_words(day)}</text>")
    return "".join(parts)


def _offices(roster: Roster) -> dict[str, tuple[str, str, str, Person]]:
    found: dict[str, tuple[str, str, str, Person]] = {}
    for organization, members in roster.people.items():
        for key, person in members.items():
            found[f"{organization} | {key}"] = (person.name, person.labels[0] if person.labels else "", organization,
                                                person)
    return found


def _from(person: Person) -> str:
    """Who decided the office, and who gave the emails when that was someone else."""
    words = html.escape(person.decided_by)
    if person.emails and person.emails_from and person.emails_from != person.decided_by:
        words += f"<br><span class=muted>email: {html.escape(person.emails_from)}</span>"
    return words


def _asked(roster: Roster) -> set[str]:
    return {line.split(": ", 1)[1].split(":")[0] for line in roster.reviews if ": " in line}


def offices_table(before: Roster, after: Roster) -> str:
    was, now = _offices(before), _offices(after)
    asked = _asked(after)
    rows: list[str] = []
    for key in sorted(set(was) | set(now)):
        name, label, organization, person = now.get(key) or was[key]
        office_key = key.split(" | ", 1)[1]
        if office_key in asked:
            kind, word = "asked", "under review"
        elif key not in was:
            kind, word = "joined", "joined"
        elif key not in now:
            kind, word = "left", "left"
        else:
            kind, word = "kept", "same"
        place = "" if organization == "council" else f" <span class=muted>({html.escape(organization)})</span>"
        rows.append(f"<tr class=row--{kind}><td>{html.escape(label)}{place}</td>"
                    f"<td data-label=Before>{html.escape(name) if key in was else '<span class=muted>nobody</span>'}</td>"
                    f"<td data-label=After>{html.escape(name) if key in now else '<span class=muted>nobody</span>'}</td>"
                    f"<td>{word}</td><td data-label=From>{_from(person) if key in now else ''}</td></tr>")
    held = [line for line in after.reviews if "held" in line]
    note = "<p class=muted>The organization roster left out most of its people, so it is held for review.</p>" if held else ""
    return (f"<table class=offices><thead><tr><th>Office</th><th>Before</th><th>After</th><th></th><th>From</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>{note}")

