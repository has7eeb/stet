-- Vectors from two different models look alike but cannot be compared. The live server asks for this list when it
-- starts, and stops if it does not match its own model. It gives the names of models and nothing about documents.
CREATE FUNCTION stet.embedding_models() RETURNS text[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT coalesce(array_agg(DISTINCT embedding_model), '{}') FROM stet.passages WHERE embedding IS NOT NULL
$$;
REVOKE ALL ON FUNCTION stet.embedding_models FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stet.embedding_models TO stet_app;
