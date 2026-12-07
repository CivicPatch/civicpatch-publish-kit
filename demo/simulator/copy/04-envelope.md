# 4. What an update contains

An update is one CloudEvent (version 1.0) in JSON. It has three layers:

```json
{
  "specversion": "1.0", "id": "...", "source": "...",
  "type": "...", "subject": "...", "time": "...", "dataschema": "...",
  "data": {
    "organization_label": "...",
    "agent": { "type": "bot" },
    "records": [ { "name": "...", "label": "...", "source_url": "..." } ]
  }
}
```

### The envelope

| Field | | Meaning | Example |
|---|---|---|---|
| `id` | MUST | Your own id for this update. Use a new one each time. If we get the same id twice with the same content, we ignore the second one. If the content differs, we refuse it. | `ev-2026-12-01-000123` |
| `source` | MUST | Your website. We show it as where the data came from. | `https://example.org` |
| `type` | MUST | `org.civicpatch.organization_roster` if you are sending everyone in the organization. `org.civicpatch.people_changes` if you are sending only some people. | `org.civicpatch.organization_roster` |
| `subject` | MUST | The place the update is about, as its jurisdiction OCD ID. | `ocd-jurisdiction/country:us/state:wa/place:seattle/government` |
| `dataschema` | MUST | The version of our format you wrote this update for, as the URL of its schema. | `https://civicpatch.org/schemas/updates/v1.json` |
| `time` | MUST | When you last checked your source. | `2026-12-01T17:00:00Z` |

### data

| Field | | Meaning | Example |
|---|---|---|---|
| `records` | MUST | The people, one record each (section 5). A roster with no records says the organization is now empty. | `[ ... ]` |
| `organization_label` | MUST in a roster | The one organization a roster covers, as your source writes it. Leave it out of people changes; their records name their own. | `Seattle City Council` |
| `agent` | MAY | Who made the update: a person, or a scrape or LLM. Defaults to `bot`. | `{ "type": "bot" }` |

### data.agent

A `human` update counts as an edit by a civicpatch user. It beats every update from a scrape or an LLM and skips review, so a mistake goes live at once. Never mark an update `human` from code. Your key needs our permission to send one, or we refuse it.

| Field | | Meaning | Example |
|---|---|---|---|
| `type` | MUST | `human` if a person entered or checked every record against the source. `bot` if a scrape or an LLM made it. | `human` |
| `id` | MAY if human | Your own id for that person, the same each time. Not their name or email. | `staff-42` |
| `name` | MAY if human | The person's name. We show it beside the update. | `Ana Ruiz` |
| `model` | MAY if bot | The LLM used, if any. | `claude-opus-5-5` |
