# civicpatch-publisher

SDKs for writing rosters of elected officials in civicpatch's update format, then sending them to
civicpatch or writing them as a feed.

| Folder | What |
|---|---|
| `schema/` | The update format as a JSON Schema, generated from the Python models. Every SDK checks against it |
| `sdks/python/` | The Python SDK, its own uv project |
| `sdks/node/` | The Node SDK (not started) |
| `demo/firefox-extension/` | The browser extension that turns a council page into an update (not started) |
| `demo/data/` | Each demo publisher's data, one folder each (not started) |
| `demo/simulator/` | A model of the update rules, the working document that explains them, and a local fake of `POST /api/v1/updates` |
| `demo/site/` | The demo site: for now the working document, built from `demo/simulator/` |

Each SDK and demo is its own project with its own `mise.toml`, listed in the root's `config_roots`; its
tasks run from the root as `//<folder>:<task>`. Each SDK gets its own publish workflow.

## Development

Needs [mise](https://mise.jdx.dev); it installs uv.

1. `mise trust` in the root and in each project with a `mise.toml`, then `mise install`.
2. `mise run check` runs every project's lint, type checks and tests. CI runs the same. It worked if it
   ends with `Finished` and no task failed.
3. After changing the Python models, `mise run //sdks/python:schema` rewrites `schema/update.v1.json`.
   A test fails until you do.
4. `mise run //sdks/python:build` builds the Python package into `dist/python/`.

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
   until Ctrl-C. It listens on this machine's Tailscale address (`tailscale ip -4`), or on 127.0.0.1 when
   Tailscale isn't running; `DEMO_HOST=<ip> mise run demo` picks another.
   The simulator's fake `POST /api/v1/updates` takes an `X-Publisher` header in place of the API key; its
   state is in memory, so a restart resets it. It worked if both pages load and
   `curl -s http://<that address>:8766/roster` prints JSON.
2. `mise run //demo/simulator:report` prints each scenario and whether the rules do what a person wants.
3. Commit `demo/site/` after changing the simulator or `copy/*.md`; `mise run demo` rebuilds it, and so does
   `mise run //demo/simulator:build` alone.

## Publishing the demo site

`demo/site/` is published to GitHub Pages by the Publish site workflow on each push to `main` that
changes it.

One-time setup:

1. On GitHub, under Settings, Pages, set Source to "GitHub Actions".
2. Run the workflow once: `gh workflow run publish-site.yml`. It worked if the run is green and the
   URL it shows on the deploy job serves the site.
