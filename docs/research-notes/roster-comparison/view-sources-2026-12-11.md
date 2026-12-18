# View research sources (2026-12-11)

- Ataccama MDM, "Comparing records": side-by-side records, differing values in bold, a "show differences" filter,
  layout flips by record count. https://docs.ataccama.com/mdm/latest/exploring-master-data/comparing-records.html
- US 8626773, "Aligning records for visual comparison": a reference record with the others aligned beside it,
  mismatched fields highlighted, a per-field match icon. https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8626773
- GOV.UK content design, tables: one value per cell, unambiguous headers, use a table only when needed.
  https://gov.uk/guidance/content-design/tables
- Home Office design system, tables: multi-level row/column headers are unlikely to be usable with a screen reader.
  https://design.homeoffice.gov.uk/accessibility/page-structure/tables

## Second round: how to show places with their differences (2026-12-11, after the first prototype)

- NN/g, "Data tables": a row's details can open in a modal, a nonmodal side panel or separate window, or an
  accordion in the row; the first two cover part of the table but keep its data reachable. https://nngroup.com/articles/data-tables
- Carbon, data table usage: expandable rows hold a little extra data; when the expanded area feels cramped, use a
  dedicated page, side panel or another table. https://carbondesignsystem.com/components/data-table/usage/
- Carbon, data table accessibility: expandable rows behave like accordions. https://carbondesignsystem.com/components/data-table/accessibility/
- American Express, data table: keep summary data in the row, don't bury essential data in the expansion, give
  expandable rows a clear affordance. https://designinternet-qaeusw1green.americanexpress.com/components/tables-and-data/data-table/usage
- Visa, dynamic table: expandable rows follow accordion guidance; send heavy content to a separate page.
  https://design.visa.com/patterns/dynamic-table/usage/
- Adrian Roselli, "Table with Expando Rows": rows inserted into a table confuse screen readers' row and column counts.
  https://adrianroselli.com/2019/09/table-with-expando-rows.html ; W3C WAI-IG thread (2025): an accordion holding
  a table may suit better. https://lists.w3.org/Archives/Public/w3c-wai-ig/2025OctDec/0075.html
- Datafold, data diff results: one row per key with both sources' values side by side, divergent values highlighted;
  a separate tab for rows only one side has. https://docs.datafold.com/data-diff/cross-database-diffing/results
- Lightup, data reconciliation: source and target side by side with a match percentage. https://lightup.ai/wp-content/uploads/2024/08/Lightup-Data-Reconciliation_Datasheet.pdf
