# Roster comparison

Each publisher's module (`publishers/`) turns its source into one file per state and level,
`feeds/<state>/<publisher>/<level>.jsonl` (level: local, county or state). A line is one organization with its posts,
`people` and `memberships`, all Open States' [civic_schemas](https://github.com/openstates/jurisdictions) records
(`Roster` in `publishers/rosters.py`). The comparison reads only those files, for the places in `sample.tsv`, and writes
`page/index.html`, one self-contained file.

The page is the only output committed. The raw data and the files are never committed or uploaded (`.gitignore`):
the Creyton workbook, jurisdictional.org's responses (`inputs/`), and the files made from them. jurisdictional.org's
terms need an agreement before a copy of its data is published, and its ODbL license asks for credit on what is made
from it: the page's Sources list gives that credit, from each publisher's license in `feeds.yaml`. Get them back like this,
from the repo root (or this folder):

1. Put the Creyton workbook somewhere local and point at it:
   `export CREYTON_WORKBOOK=~/plans/civicpatch/civicpatch-publish-kit/"CA Jurisdiction Factory v0.1.xlsx"`.
   Worked when: `ls "$CREYTON_WORKBOOK"` lists it.
2. Fetch jurisdictional.org's council positions and each official's person record (its `email` and `url`):
   `JURISDICTIONAL_TOKEN=<your API key> mise run fetch` (a key from jurisdictional.org Settings → API Tokens; it is
   sent as a Bearer token and never saved). This spends about 3 reads per place plus 1 per person, and stops with
   10 reads still in hand; a rerun reads only what isn't cached. Worked when: each folder in `inputs/jurisdictional/`
   holds a `people-<id>.json` per official, and a second run prints no `read` lines.
   For every city in a state instead of the sample: `mise run fetch-state` with the key set (`STATE=<xx>`, default
   `ca`). It stops near the key's daily limit; run it again after the reset (midnight UTC) and it carries on from the
   cache. Worked when: a run prints no `read` lines and no `failed` list.
3. Make the files: `mise run feeds`, in a terminal. The first time, it asks for each publisher's title, website and
   data license, as the source states it, and saves the answers in `feeds.yaml`; edit that file to change them.
   civicpatch's data is read live from its public Parquet. Worked when it prints a line per state and publisher
   (`ca/creyton/local: 25 organizations, nothing changed` on a rerun). A run replaces a publisher's file, whole or not
   at all. It keeps an organization's last line when a row about one of its people can't be used, or when the source
   failed to answer for that place, and empties the line of one the source no longer lists. Rows it can't use are
   printed as "left out" and listed at the bottom of the page.
   If it stops with "not in civic_schemas", our fields changed since that file was written: move the file it names
   away and run again.
4. Build and serve: `mise run compare` (`mise run serve` in this folder). It runs step 3 again first;
   `STATE=<xx>` picks the state (default `ca`), `DEMO_HOST=<address>` serves beyond this machine.
   Worked when: `http://127.0.0.1:8771/` shows the places list. Commit `page/index.html` after a rebuild you want kept.
   `uv run python build.py <state> --files` also copies each publisher's file into `page/data/` and links it under
   Sources. Those copies are never committed, so don't commit a page built that way: its links would be dead.
