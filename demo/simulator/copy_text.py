"""Part I's text, read from copy/*.md on every page load, so an edit shows on the next refresh."""

import re
from pathlib import Path

import markdown

COPY = Path(__file__).parent / "copy"
EXAMPLE_COLUMN = 4


def _label_examples(table_html: str) -> str:
    def row(match: re.Match[str]) -> str:
        cells = re.split(r"(?=<td)", match.group(0))
        if len(cells) > EXAMPLE_COLUMN:
            cells[EXAMPLE_COLUMN] = cells[EXAMPLE_COLUMN].replace("<td>", "<td data-label=Example>", 1)
        return "".join(cells)
    return re.sub(r"<tr>.*?</tr>", row, table_html, flags=re.DOTALL)


def _section(path: Path) -> tuple[str, str, str]:
    title, _, body = path.read_text().partition("\n")
    rendered = markdown.markdown(body, extensions=["tables", "def_list", "fenced_code"])
    rendered = _label_examples(rendered.replace("<table>", "<table class=spec>"))
    # Code blocks scroll sideways, so each takes focus for keyboard scrolling.
    rendered = rendered.replace("<pre>", "<pre tabindex=0>")
    return path.stem.split("-", 1)[1], title.removeprefix("# ").strip(), rendered


def part_one() -> list[tuple[str, str, str]]:
    return [_section(path) for path in sorted(COPY.glob("*.md"))]
