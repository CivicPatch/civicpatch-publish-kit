# Roster comparison: what each publisher has, and how it becomes JSONL

Research for part 2 of the demo (plan: `plans/2026-12-11-roster-comparison.md`). Sources are in
`docs/research-notes/roster-comparison/`. Scope is California cities and towns.

## The target: one roster event per place

Each adapter writes CloudEvents JSONL in the shape `schema/update.v1.json` defines. That file is the reference;
this is only the outline:

```
{ type: org.civicpatch.organization_roster
  subject: ocd-jurisdiction/country:us/state:ca/place:<slug>/government   <- the join key everywhere
  data: { organization_name, agent, records: [Record, ...] } }

Record: name*  label*  source_url*  email  phone  url  image  other_names  start_date  end_date
        (* required)
```

The feed for each publisher goes to `html.wizards.cafe/<publisher>/`, with one `datapackage.json` per publisher.

## How the publishers line up

```
                  place key            person key       post                term dates     contact
creyton      geoid + ocd id       person_id         RoleTerm.title       valid_from/to  email/phone (~20%)
civicpatch   ocdid + data.geoid   people.id         roles.label + post   membership     emails/phones/urls
juris'nal    jid place:<geoid>    people.id         position.label       tenure         person detail only
                    |
                    +-- all three meet on the Census GEOID; civicpatch's jurisdictions map GEOID -> ocdid
```

Example checked: Vacaville is `0681554` in Creyton's batch tab and in civicpatch's `jurisdictions.data.geoid`.

## creyton: "CA Jurisdiction Factory v0.1" spreadsheet

The whole workbook (`CA Jurisdiction Factory v0.1.xlsx`, downloaded 2026-12-11, kept outside git in the plans
folder). Its ids are text keys (`jurisdiction-ca-vacaville`, `person-ca-vacaville-…`, `office-ca-vacaville-district-1`),
and the tabs link through them.

```
01_Jurisdiction ─┬─ 02_Division ◄──── 04_Office.represented_division_id
 (ocd id, geoid) ├─ 03_Body ◄──────── 04_Office.body_id
                 ├─ 05_Person ◄─┐
                 └─ 04_Office ◄─┴──── 06_RoleTerm (person_id, office_id)   one row = one membership
                                      07_LeadershipRole (person_id, body_id) Mayor, Mayor Pro Tem, Vice Mayor …
 08_SourceEvidence (source_id → url) ◄── source_ids on most tabs (";"-separated)
```

| Tab | Rows | What it holds | Used for |
|---|---|---|---|
| `01_Jurisdiction` | 483 | place: name, geoid, `ocd_jurisdiction_id`, county, government form, official_url | `subject` (Creyton has its own OCD id), `geoid` |
| `02_Division` | 1,584 | citywide and district divisions; `ocd_division_id` on 994 | the division part of `label` |
| `03_Body` | 483 | one council per place | `organization_name` |
| `04_Office` | 2,726 | each office: office_type, selection_method, `represented_division_id`, occupancy (17 VACANT) | the division part of `label`; vacancies |
| `05_Person` | 2,745 | canonical_name, email (627), phone (541), aliases (29), official_url, `civicpatch_id` (1) | `name`, `email`, `phone`, `other_names`, `source_url` |
| `06_RoleTerm` | 2,807 | who holds which office: title, valid_from (98), valid_to (1), status CURRENT 2,708 / ENDED 99 | the records; `label`, `start_date`, `end_date` |
| `07_LeadershipRole` | 777 | Mayor, Mayor Pro Tem, Vice Mayor … per person | leadership, if the view shows it |
| `08_SourceEvidence` | 1,995 | source_id → url, publisher, type, accessed_at | `source_url` when a row has source_ids |
| `09_SourceAssertion` | 8,208 | one sourced claim per row (subject, predicate, value) | not used: per-field provenance, later |
| `10_IdentifierCrosswalk` | 966 | GEOID and GEOIDFQ per place only | not used: no person ids to other publishers |
| `00_Batch_Status`, `11_KnownGap`, `12_AddressTest`, `13_QA`, `14`–`22`, intake sheets | | Creyton's production tracking | not used |

Field by field, as civicpatch source records:

| Record field | From | Note |
|---|---|---|
| (event) `subject` | `01_Jurisdiction.ocd_jurisdiction_id` | |
| `organization_name` | `03_Body.name` via `06_RoleTerm.body_id`; with no body, the place's government (`01_Jurisdiction`: "City of Vacaville") | |
| `name` | `05_Person.canonical_name` | |
| `label` | `06_RoleTerm.title`, plus `07_LeadershipRole.role_title` if not already in it, then the division's name when the office is not citywide | e.g. "Mayor Pro Tem, Council Member, District 3" |
| `source_url` | `08_SourceEvidence.url` for the first of `06_RoleTerm.source_ids`, else of `05_Person.source_ids` | the source Creyton cites; every sample term has one |
| `email`, `phone` | `05_Person.email`, `phone` | |
| `image` | `05_Person.image_url` | empty in every sample row |
| `other_names` | `05_Person.aliases` | |
| `start_date`, `end_date` | `06_RoleTerm.valid_from`, `valid_to` | mostly empty |
| (filter) | `06_RoleTerm.status = CURRENT` | |

Vacaville, checked: Creyton has 9 current terms (Mayor, 6 district council members, City Clerk, City Treasurer);
civicpatch has 7 (no clerk or treasurer). The same 7 names in both.

## civicpatch: open-data Parquet

The open-data page (open-data.civicpatch.org) runs DuckDB in the browser over public Parquet files listed in
`https://cdn.civicpatch.org/parquet/manifest.json`. Those columns are civicpatch's database names, so
[civicpatch-current-memberships-ca.sql](research-notes/roster-comparison/civicpatch-current-memberships-ca.sql) turns them
back into civicpatch's own source-record fields (`SourceRecord` in civicpatch-tools
`civicpatch.org/src/core/projection/facts.py`, the same fields as `update.v1`'s Record). The open-data page runs it
as is (the query is in its URL), and the adapter runs the same SQL in DuckDB against the same files.

| Record field | Parquet source | Note |
|---|---|---|
| (event) `subject` | `jurisdictions.jurisdiction_ocdid` | |
| `organization_name` | `organizations.name` | |
| `name` | `people.name` | |
| `label` | the post's role (`roles.label`), the membership's own label when it says something else (`memberships.label`), then the post's district or ward from `posts.division_ocdid` | e.g. "Member, Mayor, District 3"; civicpatch resolves it on ingest |
| `source_url`, `email`, `phone`, `url` | first item of `people.source_urls`, `emails`, `phones`, `urls` | lists in Parquet, one value in a Record |
| `image` | `people.image` | never `cdn_image` (civicpatch's own copy) |
| `other_names` | `people.other_names` | |
| `start_date`, `end_date` | `memberships.start_date`, `end_date` | text, often empty |
| (filter) | `memberships.closed_at IS NULL` | current memberships only |

One row per person per body. A label lists two roles when the membership's label differs from the post's role
("Member, Mayor"); Creyton's do too (below).

California today: 483 local jurisdictions, 520 places with current memberships (counties included), 2,816 current
memberships.

## jurisdictional.org: API

From the docs saved at `docs/research-notes/roster-comparison/jurisdictional-llms-2026-12-11.txt`. The public data
repo (github.com/jurisdictional/data) has jurisdiction files only: its bodies, positions and people folders are
empty, and it has no California places. So officials come from the API.

| Object | Endpoint | Fields we use |
|---|---|---|
| Jurisdiction | `GET /api/v1/jurisdictions?jid=place:<geoid>` | id, `ocd_id` (the place's OCD **division** id; no jurisdiction id), geoid |
| Body | `GET /api/v1/jurisdictions/:id/bodies` | id, name (`organization_name`) |
| Position + tenure | `GET /api/v1/bodies/:id/positions` | label, `current_tenure.person` (name), start_date, end_date, source_url (else the person's page, jurisdictional.org/people/<id>), verified_on, `incoming_holder` |
| Person | `GET /api/v1/people/:id` | `email`, `url`, `wikipedia_url`, identifiers, portrait, current positions; **no phone field**. Not in the positions response, so 1 read per person: skipped so far |
| (shortcut) | `GET /api/v1/jurisdictions/:id?include=officials` | names and labels, but no dates or source_url, which a Record requires |

Contact details, checked 2026-12-11 without spending reads: the person response recorded in jurisdictional's own
CLI repo (github.com/jurisdictional/jurisdictional-cli, `responses/get/api/v1/people/1.json`; copy kept locally in
`research-notes/roster-comparison/jurisdictional-jid-2026-12-11/`) has `email`, `url` and `wikipedia_url` and no
phone. Their person pages show the same under "Contact & Links": 1 of 6 sample people had an email
(jurisdictional.org/people/33776), the rest "No contact information yet". Bulk CSV/JSON is offered by email
(support@jurisdictional.org, "Get the data" on /developers). `/api/mcp/tools` counts as an API read.

Reads per city: 1 (jid) + 1 (bodies) + 1 per body, usually 3. Limits: 100 a day per IP without a key, 2,000 with a
free key. That means about 30 cities a day without a key; all 483 cities with the key, in about 1,500 reads.

## Audit: facts a source record can't hold

A source record has one `label`, one of each contact field, and no ids. Anything else a publisher knows either
folds into a Record field or is dropped. Decided so far: role and division fold into `label`.

| Fact | Creyton | civicpatch | jurisdictional | Proposed |
|---|---|---|---|---|
| Role | `RoleTerm.title` | `roles.label` | `position.role` | **in `label`** (decided) |
| Division / district | `Office.represented_division_id` → `Division.name` | `posts.division_ocdid` | in `position.label` already | **in `label`** (decided) |
| Leadership (Mayor Pro Tem, Vice Mayor) | `07_LeadershipRole` | its own post/role | `holder.leadership_role` | in `label`, like a second role |
| Vacant post | `Office.occupancy_status = VACANT` (17) | absent | `current_tenure: null`, `vacancy` | dropped: a Record needs a `name` |
| Incoming holder | — | — | `incoming_holder` | dropped (the roster is who sits today) |
| Ended term | `RoleTerm.status = ENDED` (99) | `closed_at` set | `end_date` past | dropped: a roster lists current holders; absence means gone |
| Elected vs appointed / at-large | `Office.selection_method` | — | `appointed_by` | dropped, or into `label` ("Mayor (appointed)")? |
| More than one email / phone / url / source | 1 each | lists | 1 each | first only |
| Source per field | `09_SourceAssertion` | `source_labels` | `verified_on` | dropped; one `source_url` per record |
| Person ids (civicpatch_id, ocd-person, wikidata) | `Person.civicpatch_id` (1 row) | `people.id` | `identifiers` | dropped; people are matched by name (`resolve_people_ids`) |
| Given / family name | `given_name`, `family_name` | — | `first_name`, `last_name` | joined into `name` |
| Photo | `image_url` (empty) | `image`; `cdn_image` never | `portrait`, `image_url` + licence | `image`; licence dropped |
| Party | — | — | `political_affiliation` | dropped (nonpartisan offices) |
| Confidence | `RoleTerm.confidence` | — | — | dropped |
| Place GEOID | `Jurisdiction.geoid` | `jurisdictions.data.geoid` | `geoid` | not in the event; the comparison maps `subject` → GEOID |

## The view (proposed, 2026-12-11)

Sources: [view-sources-2026-12-11.md](research-notes/roster-comparison/view-sources-2026-12-11.md). What they agree
on: line the publishers up in columns, show where they differ rather than everything, offer a "differences only"
filter. The accessibility guidance adds: one value per cell, one level of headers per table, so each screen gets
its own simple table rather than one large nested one.

Three screens, each one plain table, linked by drill-down: state → place → person. Creyton and civicpatch values
are real (checked 2026-12-11, below); jurisdictional's are invented (no reads spent yet).

```
1. State                                                       California · 25 places
┌──────────────┬─────────┬────────────┬────────────────┬────────┬───────────┐
│ Place        │ creyton │ civicpatch │ jurisdictional │ agree  │ differ    │
├──────────────┼─────────┼────────────┼────────────────┼────────┼───────────┤
│ Vacaville    │ 9       │ 7          │ —  not read    │ 7      │ 2 people  │
│ Santa Ana    │ 7       │ 7          │ —  not read    │ 4      │ 6 people  │
└──────────────┴─────────┴────────────┴────────────────┴────────┴───────────┘
 counts = people on the roster;  agree = in every publisher that covers the place

2. Place: Vacaville                                [x] differences only
┌───────────────────────┬──────────────────────┬──────────────────────┬──────────────────────┐
│ Person                │ creyton              │ civicpatch           │ jurisdictional       │
├───────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Michelle Thornbrugh   │ City Clerk           │ office not tracked   │ —  not read          │
│ Jay A. Yerkes         │ City Treasurer       │ office not tracked   │ —  not read          │
└───────────────────────┴──────────────────────┴──────────────────────┴──────────────────────┘
 Not on any roster: 0 vacant posts (creyton) · vacancies not offered (civicpatch)

3. Person: Michael Silva, Vacaville
┌────────────┬────────────────┬────────────────────┬────────────────────────┐
│ Field      │ creyton        │ civicpatch         │ jurisdictional         │
├────────────┼────────────────┼────────────────────┼────────────────────────┤
│ label      │ Council Member,│ Member, District 3 │ Council Member,        │
│            │ District 3     │                    │ District 3             │
│ email      │ Michael.Silva@…│ michael.silva@…    │ not offered            │
│ phone      │ (707) 438-5929 │ (707) 438-5929     │ not offered            │
│ image      │ not offered    │ blank              │ https://…              │
│ start_date │ blank          │ blank              │ 2022-12-13             │
│ source_url │ cityofvacav…   │ cityofvacav…       │ cityofvacav…           │
└────────────┴────────────────┴────────────────────┴────────────────────────┘
 blank = offered but empty here · not offered = empty everywhere in that publisher's feed
```

A differing value is marked in text ("differs"), not by colour alone. Labels are compared after civicpatch's role
resolution, so "Member" and "Council Member" count as the same role, and the original text is still shown.

### Sanity check against the data (2026-12-11)

Creyton's workbook against civicpatch's query, people tied with civicpatch-tools `shared.resolve_people_ids`
(script: scratch, not kept).

- 469 places in both (Creyton 483, civicpatch 520). Every person matches in 343; 2,432 people matched, 204 only in
  Creyton, 66 only in civicpatch, 4 ambiguous (the same name twice in one civicpatch place).
- Most Creyton-only people hold offices civicpatch doesn't track: City Treasurer 63, City Clerk 53, City
  Attorney 8. The place view says "office not tracked" for these, not "missing".
- Creyton's OCD ids use hyphens (`place:rolling-hills`) where civicpatch uses underscores (`place:rolling_hills`):
  179 of 469 differ. The official registry (opencivicdata/ocd-division-ids, `us_census_places.csv`) uses
  underscores: 1 hyphenated CA place id out of 482. jurisdictional agrees: `ocd_id` for Rolling Hills, Santa Ana and
  Vacaville is `…/place:rolling_hills`, `…/place:santa_ana`, `…/place:vacaville` (3 reads, responses in
  `research-notes/roster-comparison/jurisdictional-jid-2026-12-11/`, kept local: raw data is not committed). So Creyton's ids are the non-standard ones;
  the join stays on GEOID, and Creyton's `subject` takes civicpatch's ocdid for that GEOID.
- Creyton's division names repeat the body ("Vacaville City Council District 1"), like the registry's own names
  ("Santa Ana CA City Council ward 1"). Neither is the city's wording; the official part is the OCD division id.
  So the Creyton adapter builds the division text from `ocd_division_id` with civicpatch's rule ("Ward 1"), and only
  where Creyton has none (Vacaville's districts; the registry has none either) cuts the body's name off the name.
- Real disagreements exist: Santa Ana's mayor is Dan Shimell in Creyton and Valerie Amezcua in civicpatch, and
  wards 4 and 6 differ too.
- Emails: 399 matched people have the same email in both; civicpatch alone has one for 1,393, Creyton alone 87.
