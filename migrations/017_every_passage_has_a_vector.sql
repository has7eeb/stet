-- The name of the model alone does not prove that a passage has its vector. The server does not start without it.
CREATE OR REPLACE FUNCTION stet.embedding_models() RETURNS text[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT coalesce(array_agg(DISTINCT CASE WHEN embedding IS NULL THEN 'no model' ELSE embedding_model END), '{}')
  FROM stet.passages WHERE embedding_model IS NOT NULL
$$;
