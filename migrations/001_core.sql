-- Core tables and the access rules that protect them.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS stet;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'stet_app') THEN
    CREATE ROLE stet_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
END $$;

CREATE TABLE stet.workspaces (
  id    int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  key   text NOT NULL UNIQUE,
  name  text NOT NULL
);

CREATE TABLE stet.users (
  id           int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  key          text NOT NULL UNIQUE,
  display_name text NOT NULL,
  role_label   text NOT NULL,
  -- Demo accounts can be listed and chosen without signing in. Never set this for a real person.
  is_demo      boolean NOT NULL DEFAULT false
);

CREATE TABLE stet.access_groups (
  id           int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace_id int NOT NULL REFERENCES stet.workspaces ON DELETE CASCADE,
  key          text NOT NULL,
  name         text NOT NULL,
  UNIQUE (workspace_id, key),
  UNIQUE (id, workspace_id)
);

CREATE TABLE stet.memberships (
  user_id         int NOT NULL REFERENCES stet.users ON DELETE CASCADE,
  access_group_id int NOT NULL REFERENCES stet.access_groups ON DELETE CASCADE,
  PRIMARY KEY (user_id, access_group_id)
);

CREATE TABLE stet.sources (
  id              int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace_id    int NOT NULL REFERENCES stet.workspaces ON DELETE CASCADE,
  key             text NOT NULL,
  name            text NOT NULL,
  kind            text NOT NULL,
  -- 1 is the strongest kind of source (law), 5 the weakest (chat). Each workspace sets its own order.
  authority       int NOT NULL CHECK (authority BETWEEN 1 AND 5),
  last_checked_at timestamptz,
  UNIQUE (workspace_id, key),
  UNIQUE (id, workspace_id)
);

-- The access group is part of every foreign key below. A passage can therefore never have a different
-- group from its document, and changing the document's group changes its passages in the same statement.
CREATE TABLE stet.documents (
  id              int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace_id    int NOT NULL,
  source_id       int NOT NULL,
  access_group_id int NOT NULL,
  key             text NOT NULL,
  title           text NOT NULL,
  owner           text,
  url             text,
  licence         text,
  synthetic       boolean NOT NULL DEFAULT false,
  -- A fingerprint of everything loaded for this document, so an unchanged document is skipped.
  content_sha256  text NOT NULL DEFAULT '',
  UNIQUE (workspace_id, key),
  UNIQUE (id, workspace_id, access_group_id),
  FOREIGN KEY (source_id, workspace_id) REFERENCES stet.sources (id, workspace_id) ON DELETE CASCADE,
  FOREIGN KEY (access_group_id, workspace_id) REFERENCES stet.access_groups (id, workspace_id)
);

CREATE TABLE stet.document_versions (
  id              int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  document_id     int NOT NULL,
  workspace_id    int NOT NULL,
  access_group_id int NOT NULL,
  label           text NOT NULL,
  published_on    date,
  -- When the file last changed. This is not the date a rule starts, so the two are kept apart.
  file_changed_on date,
  valid_from      date,
  valid_to        date,
  -- What the publisher itself says about the document, and the heading it is listed under.
  publisher_status text CHECK (publisher_status IN ('current', 'out of date', 'draft')),
  publisher_note   text,
  UNIQUE (document_id, label),
  UNIQUE (id, workspace_id, access_group_id),
  CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from),
  FOREIGN KEY (document_id, workspace_id, access_group_id)
    REFERENCES stet.documents (id, workspace_id, access_group_id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE stet.passages (
  id              int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  version_id      int NOT NULL,
  workspace_id    int NOT NULL,
  access_group_id int NOT NULL,
  ordinal         int NOT NULL,
  heading         text NOT NULL,
  page            int,
  -- The document title and the headings above the passage. Used to find it, never quoted as evidence.
  context         text NOT NULL DEFAULT '',
  -- The exact words of the document. Citations are checked against this column, so it is never rewritten.
  body            text NOT NULL,
  words           tsvector GENERATED ALWAYS AS (
                    setweight(to_tsvector('english', context), 'B') || setweight(to_tsvector('english', body), 'A')
                  ) STORED,
  embedding       vector(384),
  embedding_model text,
  UNIQUE (version_id, ordinal),
  FOREIGN KEY (version_id, workspace_id, access_group_id)
    REFERENCES stet.document_versions (id, workspace_id, access_group_id) ON UPDATE CASCADE ON DELETE CASCADE
);
CREATE INDEX passages_words ON stet.passages USING gin (words);
CREATE INDEX passages_access ON stet.passages (workspace_id, access_group_id);

-- Who is asking. The server sets both values for one transaction only. Nothing set means nobody.
CREATE FUNCTION stet.current_user_id() RETURNS int LANGUAGE sql STABLE AS
  $$ SELECT nullif(current_setting('stet.user_id', true), '')::int $$;
CREATE FUNCTION stet.current_workspace_id() RETURNS int LANGUAGE sql STABLE AS
  $$ SELECT nullif(current_setting('stet.workspace_id', true), '')::int $$;

-- Read at the time of the question, so a removed membership counts immediately.
CREATE FUNCTION stet.readable_groups() RETURNS int[] LANGUAGE sql STABLE AS
  $$ SELECT coalesce(array_agg(m.access_group_id), '{}') FROM stet.memberships m
     WHERE m.user_id = stet.current_user_id() $$;

ALTER TABLE stet.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE stet.memberships FORCE ROW LEVEL SECURITY;
CREATE POLICY own_memberships ON stet.memberships FOR SELECT TO stet_app
  USING (user_id = stet.current_user_id());

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['documents', 'document_versions', 'passages'] LOOP
    EXECUTE format('ALTER TABLE stet.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE stet.%I FORCE ROW LEVEL SECURITY', t);
    -- The inner SELECTs run once for each query, not once for each row.
    EXECUTE format(
      'CREATE POLICY readable ON stet.%I FOR SELECT TO stet_app USING (
         workspace_id = (SELECT stet.current_workspace_id())
         AND access_group_id = ANY ((SELECT stet.readable_groups())::int[]))', t);
  END LOOP;
END $$;

ALTER TABLE stet.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE stet.users FORCE ROW LEVEL SECURITY;
CREATE POLICY self_or_demo ON stet.users FOR SELECT TO stet_app
  USING (is_demo OR id = stet.current_user_id());

ALTER TABLE stet.access_groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE stet.access_groups FORCE ROW LEVEL SECURITY;
CREATE POLICY own_groups ON stet.access_groups FOR SELECT TO stet_app
  USING (id = ANY ((SELECT stet.readable_groups())::int[]));

-- A person can see that a workspace exists only when they belong to a group in it.
ALTER TABLE stet.workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE stet.workspaces FORCE ROW LEVEL SECURITY;
CREATE POLICY member_of ON stet.workspaces FOR SELECT TO stet_app
  USING (EXISTS (SELECT 1 FROM stet.access_groups g WHERE g.workspace_id = workspaces.id));

-- A source is listed only when the person can open at least one document in it.
ALTER TABLE stet.sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE stet.sources FORCE ROW LEVEL SECURITY;
CREATE POLICY has_readable_document ON stet.sources FOR SELECT TO stet_app
  USING (workspace_id = (SELECT stet.current_workspace_id())
         AND EXISTS (SELECT 1 FROM stet.documents d WHERE d.source_id = sources.id));

GRANT USAGE ON SCHEMA stet TO stet_app;
GRANT SELECT ON stet.workspaces, stet.users, stet.access_groups, stet.memberships, stet.sources,
  stet.documents, stet.document_versions, stet.passages TO stet_app;
