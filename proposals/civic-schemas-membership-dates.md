# Term dates on Membership

Add two optional `PartialDate` fields, and keep `valid_from` and `valid_to` as full datetimes, as
[#226](https://github.com/openstates/jurisdictions/issues/226) decided:

```json
{
  "partial_term_start_date": "2022",
  "partial_term_end_date": "2026-12",
  "valid_from": "2018-12-04T00:00:00Z",
  "valid_to": null
}
```

Why:

1. `valid_from` and `valid_to` are when a person joined and left. Someone re-elected joined before their current term
   began, and a term's scheduled end doesn't mean they left.
2. A Post has one `last_known_term_end_date`, but people sharing a Post can have terms that end at different times.
3. Partial, because sources often give only a year or month for a term.
