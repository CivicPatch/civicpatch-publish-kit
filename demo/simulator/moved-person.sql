-- How often would MOVED_PERSON fire? Consecutive scrape changesets per jurisdiction; a person in the same
-- organization in both whose label set differs (case and punctuation ignored). An upper bound: wording
-- changes count too, so the examples at the end show which are real moves.
WITH scrapes AS (
  SELECT id, jurisdiction_ocdid, created_at,
         lag(id) OVER (PARTITION BY jurisdiction_ocdid ORDER BY created_at) AS previous_id
  FROM changesets
  WHERE kind = 'scrape'
),
labels AS (
  SELECT changeset_id, person_id, organization_id,
         array_agg(DISTINCT regexp_replace(lower(label), '[^a-z0-9]', '', 'g') ORDER BY regexp_replace(lower(label), '[^a-z0-9]', '', 'g')) AS label_set,
         string_agg(DISTINCT label, ' / ') AS labels_as_read
  FROM source_records
  GROUP BY changeset_id, person_id, organization_id
),
pairs AS (
  SELECT s.id, s.jurisdiction_ocdid, s.created_at, before.labels_as_read AS before_labels,
         after.labels_as_read AS after_labels, before.label_set <> after.label_set AS moved
  FROM scrapes s
  JOIN labels after ON after.changeset_id = s.id
  JOIN labels before ON before.changeset_id = s.previous_id
   AND before.person_id = after.person_id AND before.organization_id = after.organization_id
  WHERE s.previous_id IS NOT NULL
)
SELECT 'scrape pairs compared' AS measure, count(DISTINCT id)::text AS value FROM pairs
UNION ALL
SELECT 'pairs with at least one label change', count(DISTINCT id) FILTER (WHERE moved)::text FROM pairs
UNION ALL
SELECT 'people compared', count(*)::text FROM pairs
UNION ALL
SELECT 'people whose labels changed', count(*) FILTER (WHERE moved)::text FROM pairs;

-- Forty examples, newest first, to tell real moves from wording changes.
WITH scrapes AS (
  SELECT id, jurisdiction_ocdid, created_at,
         lag(id) OVER (PARTITION BY jurisdiction_ocdid ORDER BY created_at) AS previous_id
  FROM changesets
  WHERE kind = 'scrape'
),
labels AS (
  SELECT changeset_id, person_id, organization_id,
         array_agg(DISTINCT regexp_replace(lower(label), '[^a-z0-9]', '', 'g') ORDER BY regexp_replace(lower(label), '[^a-z0-9]', '', 'g')) AS label_set,
         string_agg(DISTINCT label, ' / ') AS labels_as_read
  FROM source_records
  GROUP BY changeset_id, person_id, organization_id
)
SELECT s.jurisdiction_ocdid, s.created_at::date, before.labels_as_read AS before, after.labels_as_read AS after
FROM scrapes s
JOIN labels after ON after.changeset_id = s.id
JOIN labels before ON before.changeset_id = s.previous_id
 AND before.person_id = after.person_id AND before.organization_id = after.organization_id
WHERE s.previous_id IS NOT NULL AND before.label_set <> after.label_set
ORDER BY s.created_at DESC
LIMIT 40;
