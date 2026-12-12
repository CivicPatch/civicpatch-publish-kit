"""The simulator's feeds page: each publisher's feed in `data/`, which files were read, and the last poll."""

import html
from dataclasses import dataclass

from page import APP_CSS, STYLE
from working_document import THEME_FIRST_PAINT


@dataclass(frozen=True)
class FeedState:
    publisher: str
    source: str
    listed: tuple[str, ...]
    read: frozenset[str]
    problem: str | None


@dataclass(frozen=True)
class Outcome:
    """What one line of a feed file came to."""
    publisher: str
    file: str
    line: int
    id: str
    status: str
    reason: str


def render_feeds(feeds: list[FeedState], last_poll: list[Outcome] | None, message: str | None = None) -> str:
    esc = html.escape
    rows = "".join(
        f"<tr><th scope=row>{esc(f.publisher)}<br><small>{esc(f.source)}</small></th><td>"
        + (f"<span class=problem>{esc(f.problem)}</span>" if f.problem else
           "<br>".join(f"{esc(p)} {'(read)' if p in f.read else '(not read yet)'}" for p in f.listed))
        + "</td></tr>" for f in feeds)
    if last_poll is None:
        result = "<p>Not polled yet.</p>"
    elif not last_poll:
        result = "<p>The last poll found nothing new.</p>"
    else:
        result = ("<table class=spec><caption>The last poll</caption><thead><tr><th scope=col>Publisher</th>"
                  "<th scope=col>File, line</th><th scope=col>Update</th><th scope=col>Outcome</th></tr></thead><tbody>"
                  + "".join(f"<tr><td>{esc(o.publisher)}</td><td>{esc(o.file)}, {o.line}</td><td><code>{esc(o.id)}</code></td>"
                            f"<td>{esc(o.status)}{': ' + esc(o.reason) if o.reason else ''}</td></tr>" for o in last_poll)
                  + "</tbody></table>")
    links = "".join(f"<link rel=stylesheet href=css/{name}.css>" for name in APP_CSS)
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width, initial-scale=1'><title>Feeds: civicpatch simulator</title>"
        f"<script>{THEME_FIRST_PAINT}</script>{links}<style>{STYLE}</style></head><body><main class=sim>"
        "<h1>Publishers' feeds</h1>"
        "<p>The sample feeds in <code>data/</code>, and any you add by URL. Poll now reads files not read before. "
        "Restart to start over.</p>"
        "<form method=post action=/feeds/add><label for=url>Add a feed by URL</label>"
        "<input id=url name=url type=url required placeholder='https://…/datapackage.json' size=60> "
        "<button type=submit>Add</button></form>"
        + (f"<p role=status>{esc(message)}</p>" if message else "")
        + "<form method=post action=/poll><button type=submit>Poll now</button></form>"
        f"<table class=spec><caption>Feeds</caption><tbody>{rows}</tbody></table>{result}"
        "<p><a href=/roster>The roster now, as JSON</a> · <a href=/>The working document</a></p>"
        "</main></body></html>"
    )
