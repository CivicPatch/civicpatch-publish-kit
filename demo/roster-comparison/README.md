# Roster comparison

Each publisher's module (`publishers/`) turns its source into update.v1 CloudEvents (`feeds/<state>/<publisher>/<level>/`,
the folder layout civicpatch and the simulator read); the comparison reads only those feeds, for the places in
`sample.tsv`, and writes `page/index.html`, one self-contained file.

The page is the only output committed. The raw data and the feeds are never committed or uploaded (`.gitignore`):
the Creyton workbook, jurisdictional.org's responses (`inputs/`), and the feeds made from them. jurisdictional.org's
terms need an agreement before a copy of its data is published, and its ODbL license asks for credit on what is made
from it: the page's Sources list gives that credit, from each feed's license in `feeds.toml`. Get them back like this,
from the repo root (or this folder):

1. Put the Creyton workbook somewhere local and point at it:
   `export CREYTON_WORKBOOK=~/plans/civicpatch/civicpatch-publish-kit/"CA Jurisdiction Factory v0.1.xlsx"`.
   Worked when: `ls "$CREYTON_WORKBOOK"` lists it.
2. Fetch jurisdictional.org's council seats and each seat holder's person record (its `email` and `url`):
   `JURISDICTIONAL_TOKEN=<your API key> mise run fetch` (a key from jurisdictional.org Settings → API Tokens; it is
   sent as a Bearer token and never saved). This spends about 3 reads per place plus 1 per person, and stops with
   10 reads still in hand; a rerun reads only what isn't cached. Worked when: each folder in `inputs/jurisdictional/`
   holds a `people-<id>.json` per seat holder, and a second run prints no `read` lines.
3. Make the feeds: `mise run feeds`, in a terminal. The first time, it asks for each feed's title, website and
   contact and the data's license, as the source states it, and saves the answers in `feeds.toml`; edit that file to
   change them. civicpatch's data is read live from its public Parquet. Worked when it prints a line per state
   and publisher (`ca/creyton/local: 24 rosters, 0 changed -> nothing new` on a rerun) and no schema problems; any
   record it can't send is listed as "left out". Feeds are in `feeds/<state>/<publisher>/<level>/` (level: local,
   county or state); a run only ever adds files.
4. Build and serve: `mise run compare` (`mise run serve` in this folder). It runs step 3 again first;
   `STATE=<xx>` picks the state (default `ca`), `DEMO_HOST=<address>` serves beyond this machine.
   Worked when: `http://127.0.0.1:8771/` shows the places list. Commit `page/index.html` after a rebuild you want kept.
