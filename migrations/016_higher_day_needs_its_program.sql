-- The higher limit of a day belongs to one running program. After a kill anybody could use it until its time was over.
-- That program holds the advisory lock 7382, which ends with its connection (src/stet/evaluate/spend.py).
CREATE FUNCTION stet.day_limit() RETURNS bigint
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = '' AS $$
  SELECT CASE WHEN clock_timestamp() < raised_until AND EXISTS (
    SELECT 1 FROM pg_catalog.pg_locks WHERE locktype = 'advisory' AND classid = 0 AND objid = 7382 AND granted
  ) THEN raised_day_micros ELSE day_micros END FROM stet.limits
$$;
REVOKE ALL ON FUNCTION stet.day_limit() FROM PUBLIC;

CREATE OR REPLACE FUNCTION stet.reserve_money(question bigint, most bigint, model_name text, leave bigint DEFAULT 0) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE lim stet.limits; at timestamptz; made bigint;
BEGIN
  IF current_setting('transaction_isolation') <> 'read committed' THEN RAISE EXCEPTION 'Limits need READ COMMITTED'; END IF;
  IF most IS NULL OR most <= 0 THEN RAISE EXCEPTION 'The amount must be above zero'; END IF;
  IF leave IS NULL OR leave < 0 THEN RAISE EXCEPTION 'The amount to leave cannot be below zero'; END IF;
  IF coalesce(model_name, '') = '' THEN RAISE EXCEPTION 'The model must have a name'; END IF;
  PERFORM pg_catalog.pg_advisory_xact_lock(7381);
  -- Locked, so the question cannot be closed between this look and the new call
  PERFORM 1 FROM stet.questions WHERE id = question AND outcome IS NULL FOR UPDATE;
  IF NOT FOUND THEN RETURN NULL; END IF;
  at := clock_timestamp();
  SELECT * INTO STRICT lim FROM stet.limits;
  -- `leave` counts for the day and the month as well. Without that an investigation takes the last money of the day, and
  -- none is left to write its answer.
  IF EXISTS (SELECT 1 FROM stet.calls WHERE question_id = question AND settled_at IS NULL)
     OR (SELECT count(*) FROM stet.calls WHERE question_id = question) >= lim.question_calls
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE question_id = question) + most + leave > lim.question_micros
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE reserved_at >= date_trunc('month', at, 'UTC')) + most + leave > lim.month_micros
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE reserved_at >= date_trunc('day', at, 'UTC')) + most + leave > stet.day_limit()
     -- A call that cost more than was set aside proves that the sums are wrong. Then no server spends anything until a
     -- person has looked.
     OR EXISTS (SELECT 1 FROM stet.calls WHERE cost > reserved)
  THEN RETURN NULL; END IF;
  INSERT INTO stet.calls (question_id, model, reserved_at, reserved) VALUES (question, model_name, at, most) RETURNING id INTO made;
  RETURN made;
END $$;
