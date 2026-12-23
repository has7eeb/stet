-- What replaces what, and whether to believe it. Anyone can write "this replaces the policy" in a message or a draft.
-- A link only changes the dates of a document when three things are true: the replacing document has a version that is
-- not a draft, its source is at least as strong as the source of the other one (1 is the strongest), and one of the two
-- documents says so itself, outside a draft. Any other link stays visible as a claim.
-- Every query about versions reads this view, so the rule is in one place. It runs with the rights of the reader.
CREATE VIEW stet.replacements WITH (security_invoker = true) AS
SELECT k.id, k.from_document, k.to_document, n.title, k.from_day,
       -- The version that holds the sentence
       v.id AS said_by,
       ns.authority <= os.authority
         AND v.document_id IN (k.from_document, k.to_document)
         AND v.publisher_status IS DISTINCT FROM 'draft'
         AND EXISTS (SELECT 1 FROM stet.document_versions a
                     WHERE a.document_id = n.id AND a.publisher_status IS DISTINCT FROM 'draft') AS confirmed
FROM stet.links k
JOIN stet.documents n ON n.id = k.from_document
JOIN stet.sources ns ON ns.id = n.source_id
JOIN stet.documents o ON o.id = k.to_document
JOIN stet.sources os ON os.id = o.source_id
JOIN stet.passages p ON p.id = k.passage_id
JOIN stet.document_versions v ON v.id = p.version_id
WHERE k.kind = 'replaces';
GRANT SELECT ON stet.replacements TO stet_app;

-- Without these, deleting a passage reads the whole table of links
CREATE INDEX links_passage ON stet.links (passage_id);
-- "Repeats" is proven by two sentences, so the link ends when either of them goes
ALTER TABLE stet.links ADD other_passage int REFERENCES stet.passages ON DELETE CASCADE;
CREATE INDEX links_other_passage ON stet.links (other_passage) WHERE other_passage IS NOT NULL;

COMMENT ON COLUMN stet.findings.label IS
  'What the two sentences are to each other when both apply. The dates are looked at when a finding is read.';
