-- A finding that needs the access groups X and Y was worked out from all documents of X and Y, not only from the two
-- that it shows: which names are known, which sentence is nearest, which figure is an old one. So when a document
-- leaves a group or is deleted, every finding of that group goes. The next build makes them again without it.
CREATE FUNCTION stet.forget_findings() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM stet.findings f USING stet.passages p
  WHERE p.id IN (f.one_passage, f.other_passage) AND p.access_group_id = OLD.access_group_id;
  RETURN CASE TG_OP WHEN 'DELETE' THEN OLD ELSE NEW END;
END $$;
REVOKE ALL ON FUNCTION stet.forget_findings FROM PUBLIC;
-- Before and not after, because the passages of the document must still stand in the old group
CREATE TRIGGER forget_findings_moved BEFORE UPDATE OF access_group_id ON stet.documents
  FOR EACH ROW WHEN (OLD.access_group_id <> NEW.access_group_id) EXECUTE FUNCTION stet.forget_findings();
CREATE TRIGGER forget_findings_deleted BEFORE DELETE ON stet.documents
  FOR EACH ROW EXECUTE FUNCTION stet.forget_findings();

-- "Repeats an old figure" is only true from the day on which that figure was replaced. And a sentence can say itself
-- that it counts "from 1 January 2027".
ALTER TABLE stet.findings ADD from_day date;
COMMENT ON COLUMN stet.findings.from_day IS
  'The day from which the finding counts, when one is known. What it says is only true from that day.';

-- The same view as in 009 with one change: a version that says "this replaces" and gives no day for it does so from
-- the day on which that version itself starts.
CREATE OR REPLACE VIEW stet.replacements WITH (security_invoker = true) AS
SELECT k.id, k.from_document, k.to_document, n.title,
       coalesce(k.from_day, CASE WHEN v.document_id = k.from_document THEN v.valid_from END) AS from_day,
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
