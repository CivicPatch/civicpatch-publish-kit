"""Writes the working document as a static site: index.html, plus civicpatch.org's stylesheets and fonts.

Run: mise run //demo/simulator:build. Needs a civicpatch-tools checkout beside this repo, for the stylesheets.
"""

import shutil
import sys
from pathlib import Path

from page import APP_CSS, FRONTEND
from working_document import render_document


def site_files() -> dict[str, Path]:
    """Each served path the page needs, beyond index.html, and the file it comes from."""
    styles = {f"css/{name}.css": FRONTEND / "css" / f"{name}.css" for name in APP_CSS}
    fonts = {f"fonts/{font.name}": font for font in sorted((FRONTEND / "fonts").glob("*.woff2"))}
    return styles | fonts


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(render_document())
    for served, source in site_files().items():
        target = out / served
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    print(f"wrote {out / 'index.html'} and {len(site_files())} files")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
