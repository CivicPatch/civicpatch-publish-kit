# civicpatch-publisher

SDKs for writing rosters of elected officials in civicpatch's update format, then sending them to
civicpatch or writing them as a feed.

| Folder | What |
|---|---|
| `schema/` | The update format as a JSON Schema, generated from the Python models. Every SDK checks against it |
| `sdks/python/` | The Python SDK, its own uv project |
| `sdks/node/` | The Node SDK (not started) |
| `demo/firefox-extension/` | The browser extension that turns a council page into an update (WXT, TypeScript; in progress) |
| `data/` | The demo's sample feeds, one folder per publisher; real publishers' feeds live in `open-data-<state>` repos |
| `demo/simulator/` | A model of the update rules, the working document that explains them, and a local poll of the feeds in `data/` |
| `demo/site/` | The demo site: for now the working document, built from `demo/simulator/` |

Each SDK and demo is its own project with its own `mise.toml`, listed in the root's `config_roots`; its
every command a person runs is a plain task in the root `mise.toml` (`mise run <name>`; `mise tasks` lists them). Each SDK gets its own publish workflow.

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
   The simulator's `/feeds` page shows the hosted publishers' feeds in `data/`; **Poll now** reads the
   files not read yet, as civicpatch's daily poll will. State is in memory, so a restart resets it. It
   worked if both pages load, and after Poll now `curl -s http://<that address>:8766/roster` no longer
   lists Bob Ray (Creyton's feed drops him).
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

The extension is a demo of how an update gets made, for us (you and Creyton), not for publishers, who
only give us a link per state. It opens a pull request that adds the update to a folder under `data/` in
an `open-data-<state>` repo on GitHub (e.g. `open-data-wa`); civicpatch reads the feed once it's merged.
You sign in with GitHub from the extension's Settings; nobody makes or pastes a token.

Once, by a civicpatch org owner:

1. The state repos come from Terraform in cp-infrastructure (its README, "The open-data repos"). It
   worked if `github.com/civicpatch/open-data-<state>` exists with `data/` in it.
2. Make the GitHub App under the org, not your own account: **github.com/organizations/civicpatch/settings/apps
   → New GitHub App**.
   Name it (e.g. "civicpatch publisher"), homepage the demo site; untick **Webhook → Active**; tick
   **Enable Device Flow**; **Repository permissions** Contents and Pull requests, both "Read and write";
   **Where can this GitHub App be installed?** "Only on this account". Create it.
3. On the App's page, **Install App** on civicpatch, **Only select repositories**, and pick one state
   repo. Put the installation's ID (the number ending its settings URL) in
   `local.publisher_app_installation_id` in cp-infrastructure's `github/open_data.tf` and apply there;
   Terraform then keeps every state repo on the installation.
4. Copy the App's **Client ID** (not the App ID) into `GITHUB_APP_CLIENT_ID` in
   `demo/firefox-extension/lib/github-app.ts`, commit, and `mise run extension`. It isn't secret: device
   flow uses no client secret. It worked if Settings show a **Sign in with GitHub** button that isn't greyed out.
5. For each of us who uses the extension, besides org admins: their GitHub login in
   `local.open_data_writers` in the same file, then apply. Publishers never get access.

Each person, once: open the extension's **Settings**, fill in every field (your Anthropic API key from the
Claude Console, your feed's publisher name, website, contact name and email, your state's repo as `owner/open-data-<state>`,
your folder, e.g. `creyton`) and **Save**; then **Sign in with GitHub**, allow Firefox to reach
github.com, open the link it shows, and enter the code. It worked if Settings say "Signed in as
<your login>". The sign-in lasts 8 hours and renews itself for up to 6 months.

Then on a council page: the extension's button, **Pick officials**, click the block that lists them, and
follow the review tab: Read with Claude, find the place, Build the update, then **Open the pull request**.
It worked if it shows the pull request's link, and the pull request adds one `.jsonl` file and
`data/<folder>/datapackage.json`. Pressing it again says the same update was proposed before.

Live checks, which spend a little on the Anthropic key and open a real pull request (in folder
`data/live-check/`; close it afterwards; `GITHUB_TOKEN` is any token that can push to the repo, e.g.
`gh auth token`, used only for this run):
`ANTHROPIC_API_KEY=<key> GITHUB_TOKEN=<token> GITHUB_REPO=<owner/name> mise run live`.
Each half runs only when its variables are set. It worked if no test fails.

## Publishing the demo site

`demo/site/` is published to GitHub Pages by the Publish site workflow on each push to `main` that
changes it.

One-time setup:

1. On GitHub, under Settings, Pages, set Source to "GitHub Actions".
2. Run the workflow once: `gh workflow run publish-site.yml`. It worked if the run is green and the
   URL it shows on the deploy job serves the site.
