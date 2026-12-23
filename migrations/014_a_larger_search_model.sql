-- The search by meaning uses a model with 768 numbers for each passage (docs/decisions/0013). The old vectors cannot be
-- turned into new ones, so they go, and the next load makes them again.
ALTER TABLE stet.passages ALTER embedding TYPE vector(768) USING NULL;

-- Until that load the server must not start: a search among empty vectors returns anything. So a passage without a
-- vector now counts too, under the name of the model that it had.
CREATE OR REPLACE FUNCTION stet.embedding_models() RETURNS text[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT coalesce(array_agg(DISTINCT embedding_model), '{}') FROM stet.passages WHERE embedding_model IS NOT NULL
$$;
