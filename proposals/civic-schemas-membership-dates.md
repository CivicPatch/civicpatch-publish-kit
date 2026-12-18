# Partial dates on Membership

Add three optional `PartialDate` fields, and keep `valid_from` and `valid_to` as full datetimes, as
[#226](https://github.com/openstates/jurisdictions/issues/226) decided:

```json
{
  "partial_valid_from": "2022",
  "partial_valid_to": null,
  "partial_term_end_date": "2026-12",
  "valid_from": "2022-01-01T00:00:00Z",
  "valid_to": null
}
```

Why:

1. `valid_from="2022-06", valid_to="2022"` is refused today, because `2022` becomes January 1.
2. `2022` and `2022-01-01` are stored the same, so the mappers in [#248](https://github.com/openstates/jurisdictions/issues/248) can't round-trip a year.
3. A Post has one `last_known_term_end_date`, but people sharing a Post can have terms that end at different times.
