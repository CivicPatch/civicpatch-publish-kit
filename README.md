# civicpatch-publisher

SDKs for writing rosters of elected officials in civicpatch's update format, then sending them to
civicpatch or writing them as a feed.

| Folder | What |
|---|---|
| `schema/` | The update format as a JSON Schema, generated from the Python models. Every SDK checks against it |
| `sdks/python/` | The Python SDK, its own uv project |
| `sdks/node/` | The Node SDK (not started) |
| `demo/firefox-extension/` | The browser extension that turns a council page into an update (WXT, TypeScript; in progress) |
| `demo/simulator/` | A model of the update rules, the working document that explains them, and a local poll of feeds added by URL |
| `demo/site/` | The demo site: for now the working document, built from `demo/simulator/` |

Each SDK and demo is its own project with its own `mise.toml`. Every command a person runs is a plain task in the
root `mise.toml` (`mise run <name>`; `mise tasks` lists them). Each SDK gets its own publish workflow.

## Development

Needs [mise](https://mise.jdx.dev); it installs uv.

1. `mise trust` in the root and in each project with a `mise.toml`, then `mise install`.
2. `mise run check` runs every project's lint, type checks and tests. CI runs the same. It worked if it
   ends with `Finished` and no task failed.

## Releasing the Python SDK

One-time setup:

1. On PyPI, add a trusted publisher for this repo: workflow `publish-python.yml`, environment `pypi`.
   It worked if PyPI lists it under the project's publishing settings.
2. On GitHub, create the environment `pypi` under Settings, Environments.

Each release:

1. Set the version: `cd sdks/python && uv version 0.1.1`, then commit.
2. Tag and push: `git tag python-v0.1.1 && git push origin python-v0.1.1`.
3. It worked if the Publish Python SDK workflow is green, the version is on PyPI, and the GitHub
   release has the wheel and sdist. A tag that doesn't match the package version fails the workflow.

## The simulator and working document

`demo/simulator/` uses civicpatch's own name resolver, the `shared` package from civicpatch-tools on GitHub, and
needs a civicpatch-tools checkout beside this repo for civicpatch.org's CSS and fonts.

1. `mise run demo` rebuilds `demo/site/`, then serves the site on port 8767 and the simulator on port 8766,
   until Ctrl-C, on 127.0.0.1. To listen elsewhere, such as your Tailscale address, set `DEMO_HOST` for one run
   (`DEMO_HOST=<ip> mise run demo`) or for good in `demo/simulator/mise.local.toml`, which git ignores:
   `[env]` then `DEMO_HOST = "{{exec(command='tailscale ip -4')}}"`, and `mise trust` it.
   On the simulator's `/feeds` page, add a feed by the address of its `datapackage.json` (e.g. one uploaded to
   the upload server); **Poll now** reads the files not read yet, as civicpatch's daily poll will. State is in
   memory, so a restart resets it. It worked if both pages load, and after Poll now the feed's rows say
   "accepted".
2. Commit `demo/site/` after changing the simulator or `copy/*.md`; `mise run demo` rebuilds it, and so does
   `mise run site` alone.

## The browser extension

`demo/firefox-extension/` needs Node, which its `mise.toml` installs. Its `check` type-checks, tests and
builds it.

To try it in Firefox on your own computer when the code is on another machine (as over Tailscale):

1. On the machine with the code: `mise run extension`. It builds, zips, and serves
   the zip on port 8769, on `DEMO_HOST` (set as for the demo, else 127.0.0.1). Leave it running.
2. On your computer, download `http://<that address>:8769/civicpatch-publisher-extension-<version>-firefox.zip`.
3. In Firefox, open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on…**, and pick
   the zip. It worked if "civicpatch publisher (demo)" is listed and its toolbar button opens a popup.
4. After a change, run step 1 again, download, and press **Reload**, or remove it and load the new zip.
   A temporary add-on is gone when Firefox restarts.

The extension is a demo of how a publisher could make their feed by hand. It saves each update into your
downloads folder, in `civicpatch-feed/<folder>/`, and keeps that folder's `datapackage.json` listing it;
you put the folder online, and whoever fetches the feed (civicpatch, or the simulator) reads it there.

Once, in Firefox:

1. In `about:config`, set `extensions.webextensions.keepStorageOnUninstall` to `true`. A temporary add-on
   is removed when Firefox quits, and without this its settings and the feed's file list go with it; the
   next save would then write a `datapackage.json` that has forgotten your earlier files. It worked if,
   after restarting Firefox and loading the zip again, Settings still show what you saved.
2. Open the extension's **Settings**, fill in every field (your Anthropic API key from the Claude
   Console, your feed's publisher name, website, contact name and email, and your folder, e.g.
   `creyton`) and **Save**. It worked if no field shows a problem.

Then on a council page: the extension's button; check the place it guessed from the address (change it by
state and name if it's wrong); **Pick officials**, click the block that lists them, and follow the review
tab's three steps: **Read**; check each official's card, then **Save & accept**, which builds the update and saves it; step 3 lists the feed's files, the new one on top
marked A. Click one to read it; **Delete** takes it out of `datapackage.json` and Downloads. It worked if it says
"Saved: civicpatch-feed/<folder>/…", and that folder in your downloads holds the `.jsonl` file and a
`datapackage.json` listing it. The extension's list is the record: deleting files from the folder by hand
doesn't take them off it; use **Delete**.

To have the simulator read your feed as civicpatch would, put it on a file server. The demo has one: dufs,
started by `mise run demo` on :8770, open to uploads (a re-upload replaces a file):

1. Open `http://<DEMO_HOST>:8770/` and upload your `civicpatch-feed/<folder>/` folder from your downloads.
   It worked if `http://<DEMO_HOST>:8770/<folder>/datapackage.json` opens. That address is the feed's link.
2. On the simulator's `/feeds` page, paste that link into **Add a feed by URL**, then **Poll now**. It
   worked if the poll lists your files' updates as accepted, and `/roster` shows the officials you saved.
3. After another save, upload the folder again (the new `.jsonl` file and `datapackage.json`), then
   **Poll now**.

Live check, which spends a little on the Anthropic key: `ANTHROPIC_API_KEY=<key> mise run live`. It
worked if no test fails.

## Publishing the demo site

`demo/site/` is published to GitHub Pages by the Publish site workflow on each push to `main` that
changes it, with the roster comparison's page at `/roster-comparison/`. That page is built locally, not in CI
(`demo/roster-comparison/README.md`); commit `demo/roster-comparison/page/index.html` after a rebuild to publish it.

One-time setup:

1. On GitHub, under Settings, Pages, set Source to "GitHub Actions".
2. Run the workflow once: `gh workflow run publish-site.yml`. It worked if the run is green and the
   URL it shows on the deploy job serves the site, and that URL plus `roster-comparison/` shows the places list.
