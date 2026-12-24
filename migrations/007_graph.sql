-- The knowledge graph: facts, links between documents, and findings about pairs of statements. All of it is made by
-- the owner after a load. Each row points at its proof, so it disappears together with the text that it came from.
ALTER TABLE stet.passages ADD UNIQUE (id, workspace_id, access_group_id);

CREATE TABLE stet.facts (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  passage_id      int NOT NULL,
  workspace_id    int NOT NULL,
  access_group_id int NOT NULL,
  kind            text NOT NULL CHECK (kind IN ('money', 'percentage', 'duration', 'date', 'number', 'duty')),
  amounts         text[] NOT NULL,
  -- Where the whole sentence stands in the passage
  starts_at       int NOT NULL CHECK (starts_at >= 0),
  ends_at         int NOT NULL CHECK (ends_at > starts_at),
  FOREIGN KEY (passage_id, workspace_id, access_group_id)
    REFERENCES stet.passages (id, workspace_id, access_group_id) ON UPDATE CASCADE ON DELETE CASCADE
);
CREATE INDEX facts_passage ON stet.facts (passage_id);

CREATE TABLE stet.links (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace_id  int NOT NULL REFERENCES stet.workspaces ON DELETE CASCADE,
  kind          text NOT NULL CHECK (kind IN ('replaces', 'refers to', 'applies to', 'repeats')),
  from_document int NOT NULL REFERENCES stet.documents ON DELETE CASCADE,
  to_document   int NOT NULL REFERENCES stet.documents ON DELETE CASCADE,
  -- The sentence that proves the link, and the day from which it counts when that sentence gives one
  passage_id    int NOT NULL REFERENCES stet.passages ON DELETE CASCADE,
  starts_at     int NOT NULL,
  ends_at       int NOT NULL,
  from_day      date,
  CHECK (from_document <> to_document),
  UNIQUE (from_document, to_document, kind)
);
CREATE INDEX links_to ON stet.links (to_document);

CREATE TABLE stet.findings (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace_id  int NOT NULL REFERENCES stet.workspaces ON DELETE CASCADE,
  label         text NOT NULL CHECK (label IN
                  ('same meaning', 'replaced', 'different scope', 'not in force yet', 'real conflict', 'unclear')),
  kind          text NOT NULL,
  reason        text NOT NULL,
  -- "rules", or the name of the model that decided what the rules could not
  decided_by    text NOT NULL,
  one_passage   int NOT NULL REFERENCES stet.passages ON DELETE CASCADE,
  one_starts    int NOT NULL,
  one_ends      int NOT NULL,
  other_passage int NOT NULL REFERENCES stet.passages ON DELETE CASCADE,
  other_starts  int NOT NULL,
  other_ends    int NOT NULL
);
CREATE INDEX findings_one ON stet.findings (one_passage);
CREATE INDEX findings_other ON stet.findings (other_passage);

ALTER TABLE stet.facts ENABLE ROW LEVEL SECURITY;
ALTER TABLE stet.facts FORCE ROW LEVEL SECURITY;
CREATE POLICY readable ON stet.facts FOR SELECT TO stet_app USING (
  workspace_id = (SELECT stet.current_workspace_id())
  AND access_group_id = ANY ((SELECT stet.readable_groups())::int[]));

-- A link or a finding says something about two documents, so the person must be able to read both, and the proof.
-- The inner queries run with the rights of the same person, so their own policies decide.
ALTER TABLE stet.links ENABLE ROW LEVEL SECURITY;
ALTER TABLE stet.links FORCE ROW LEVEL SECURITY;
CREATE POLICY both_readable ON stet.links FOR SELECT TO stet_app USING (
  workspace_id = (SELECT stet.current_workspace_id())
  AND EXISTS (SELECT 1 FROM stet.documents d WHERE d.id = from_document)
  AND EXISTS (SELECT 1 FROM stet.documents d WHERE d.id = to_document)
  AND EXISTS (SELECT 1 FROM stet.passages p WHERE p.id = passage_id));

ALTER TABLE stet.findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE stet.findings FORCE ROW LEVEL SECURITY;
CREATE POLICY both_readable ON stet.findings FOR SELECT TO stet_app USING (
  workspace_id = (SELECT stet.current_workspace_id())
  AND EXISTS (SELECT 1 FROM stet.passages p WHERE p.id = one_passage)
  AND EXISTS (SELECT 1 FROM stet.passages p WHERE p.id = other_passage));

GRANT SELECT ON stet.facts, stet.links, stet.findings TO stet_app;
