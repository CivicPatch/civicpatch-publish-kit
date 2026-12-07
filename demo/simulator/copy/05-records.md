# 5. Records

Each record is one person in one office. Write it the way your source writes it. You don't need our ids for organizations or offices: we match them from your words.

Every field is one value, except `other_names`, which is a list. Send one record for each label your source shows. A title such as Council President stays in the label it comes with. If someone has a second email, phone or page, send another record with the same label.

If a record has a field we don't know, we use the rest of the record and list the field on your status page.

| Field | | Meaning | Example |
|---|---|---|---|
| `name` | MUST | The person's name, as your source writes it. | `Jane Doe` |
| `label` | MUST | The office they hold, the way your source writes it. Include any district, ward or title such as Pro Tem, all in one label. | `Council Member, District 3` |
| `source_url` | MUST | The page where you found them. | `https://www.seattle.gov/council/doe` |
| `organization_label` | SHOULD | The organization's name, as your source writes it. In an organization roster, leave it out: the roster names it once. | `Seattle City Council` |
| `phone` | MAY | Their official phone number. No personal ones. | `206-555-0100` |
| `email` | MAY | Their official email address. No personal ones. | `jane.doe@seattle.gov` |
| `url` | MAY | Their official page. | `https://www.seattle.gov/council/doe` |
| `image` | MAY | A link to their photo. | `https://www.seattle.gov/images/doe.jpg` |
| `start_date` | MAY | When their term started. We show this date. | `2024-01-02` |
| `end_date` | MAY | When their term ends. We show this date. | `2027-12-31` |
| `other_names` | MAY | Other names they go by, as a list. | `["Janie Doe"]` |
