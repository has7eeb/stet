-- Money counts for the moment it was set aside, not for the moment the question was asked. Otherwise a question
-- asked just before midnight could spend money that the new day never sees.
ALTER TABLE stet.questions ADD COLUMN reserved_at timestamptz;
UPDATE stet.questions SET reserved_at = asked_at WHERE model IS NOT NULL;
CREATE INDEX questions_reserved_at ON stet.questions (reserved_at);

CREATE OR REPLACE FUNCTION stet.reserve_money(question bigint, most bigint, model_name text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE lim stet.limits; at timestamptz;
BEGIN
  IF most IS NULL OR most <= 0 THEN RAISE EXCEPTION 'The amount must be above zero'; END IF;
  IF coalesce(model_name, '') = '' THEN RAISE EXCEPTION 'The model must have a name'; END IF;
  PERFORM pg_catalog.pg_advisory_xact_lock(7381);
  -- Read the clock after waiting for the lock. now() would give the time before the wait.
  at := clock_timestamp();
  SELECT * INTO STRICT lim FROM stet.limits;
  IF (SELECT coalesce(sum(micros), 0) FROM stet.questions WHERE reserved_at >= date_trunc('month', at, 'UTC')) + most > lim.month_micros
     OR (SELECT coalesce(sum(micros), 0) FROM stet.questions WHERE reserved_at >= date_trunc('day', at, 'UTC')) + most > lim.day_micros
  THEN RETURN false; END IF;
  UPDATE stet.questions SET micros = most, model = model_name, reserved_at = at
    WHERE id = question AND model IS NULL AND outcome IS NULL;
  RETURN FOUND;
END $$;

-- A real cost above the amount set aside is still recorded in full, so the limits see it.
CREATE OR REPLACE FUNCTION stet.finish_question(question bigint, result text, tokens_in int, tokens_out int, cost bigint, took int)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
  IF cost > 0 AND EXISTS (SELECT 1 FROM stet.questions WHERE id = question AND model IS NULL)
  THEN RAISE EXCEPTION 'No money was set aside for this question'; END IF;
  UPDATE stet.questions SET outcome = result, input_tokens = tokens_in, output_tokens = tokens_out,
    micros = coalesce(cost, micros), milliseconds = took
  WHERE id = question AND outcome IS NULL;
END $$;

-- One slow query must not hold a connection until the whole request runs out of time.
DO $$ BEGIN
  EXECUTE format('ALTER ROLE stet_app IN DATABASE %I SET statement_timeout = %L', current_database(), '10s');
END $$;
