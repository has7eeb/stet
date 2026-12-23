-- The key of a saved answer holds the date of the day, so nothing older than a day can ever be found again.
CREATE OR REPLACE FUNCTION stet.saved_answer(answer_key text) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT reply FROM stet.answers WHERE key = answer_key AND made_at > now() - interval '1 day'
$$;
CREATE OR REPLACE FUNCTION stet.save_answer(answer_key text, answer jsonb) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = '' AS $$
  DELETE FROM stet.answers WHERE made_at <= now() - interval '1 day';
  INSERT INTO stet.answers (key, reply) VALUES (answer_key, answer)
    ON CONFLICT (key) DO UPDATE SET reply = excluded.reply, made_at = now()
$$;

-- The live server never needs a table of its own.
DO $$ BEGIN
  EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
END $$;
