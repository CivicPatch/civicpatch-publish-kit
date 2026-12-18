-- Every current California official on civicpatch, one row per person per body: civicpatch's source
-- record shape (update.v1 Record), so the feed is what a real publisher would send.
-- label: civicpatch's whole label for the person = the post's part (its role, A to Z when several) plus the
-- membership's own label (what the source said beyond the post, e.g. "Mayor" on a council member's), then the
-- post's district or ward, e.g. "Member, Mayor, District 3". civicpatch resolves it back on ingest.
WITH held AS (
  SELECT m.jurisdiction_ocdid, m.organization_id, m.person_id, m.post_id, po.division_ocdid, m.start_date, m.end_date,
         m.source_labels, r.priority,
         NULLIF(r.label, 'Unmatched') AS role,  -- civicpatch's placeholder for a label it couldn't resolve
         NULLIF(m.label, '') AS said,
         -- civicpatch's own rule: _DIVISION_LABELS in civicpatch-tools civicpatch.org/src/core/membership_label.py
         CASE regexp_extract(po.division_ocdid, '/([a-z_]+):[^/]+$', 1)
           WHEN 'ward'             THEN 'Ward '        || regexp_extract(po.division_ocdid, ':([^:/]+)$', 1)
           WHEN 'council_district' THEN 'District '    || regexp_extract(po.division_ocdid, ':([^:/]+)$', 1)
           WHEN 'district'         THEN 'District '    || regexp_extract(po.division_ocdid, ':([^:/]+)$', 1)
           WHEN 'precinct'         THEN 'Precinct '    || regexp_extract(po.division_ocdid, ':([^:/]+)$', 1)
           WHEN 'subdistrict'      THEN 'Subdistrict ' || regexp_extract(po.division_ocdid, ':([^:/]+)$', 1)
         END AS division
  FROM memberships m
  JOIN posts po ON po.id = m.post_id
  JOIN roles r  ON r.id = po.role_id
  WHERE m.closed_at IS NULL
)
SELECT j.jurisdiction_ocdid AS subject,
       o.name               AS organization_name,
       p.name               AS name,
       concat_ws(', ', string_agg(DISTINCT s.role, ', ' ORDER BY s.role),
                 string_agg(DISTINCT s.said, ', ' ORDER BY s.said) FILTER (WHERE s.said IS DISTINCT FROM s.role),
                 max(s.division)) AS label,
       p.source_urls[1]     AS source_url,
       p.emails[1]          AS email,
       p.phones[1]          AS phone,
       p.urls[1]            AS url,
       p.image              AS image,
       p.other_names        AS other_names,
       min(s.start_date)    AS start_date,
       max(s.end_date)      AS end_date,
       p.id                 AS person_id,
       o.id                 AS organization_id,
       max(s.post_id)       AS post_id,  -- one per row: civicpatch allows one open post per person and body
       max(s.role)          AS role,
       max(s.division)      AS division,
       max(s.division_ocdid) AS division_ocdid,
       p.emails             AS emails,
       p.phones             AS phones,
       p.urls               AS urls,
       p.source_urls        AS source_urls,
       flatten(array_agg(s.source_labels ORDER BY s.post_id)) AS source_labels,
       p.updated_at         AS updated_at
FROM held s
JOIN people p        ON p.id = s.person_id
JOIN organizations o ON o.id = s.organization_id
JOIN jurisdictions j ON j.jurisdiction_ocdid = s.jurisdiction_ocdid
WHERE j.state = 'ca'
GROUP BY j.jurisdiction_ocdid, j.name, o.id, o.name, p.id, p.name, p.source_urls, p.emails, p.phones, p.urls,
         p.image, p.other_names, p.updated_at
ORDER BY j.name, min(s.priority) NULLS LAST, p.name;
