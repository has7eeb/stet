-- One question may now need several calls, for example an investigation. Each call sets its own money aside first and
-- settles before the next one starts. One question can never cost more than its own limit, about one penny.
ALTER TABLE stet.limits ADD COLUMN question_micros bigint NOT NULL DEFAULT 12000 CHECK (question_micros >= 0);
ALTER TABLE stet.limits ADD COLUMN question_calls int NOT NULL DEFAULT 12 CHECK (question_calls >= 0);
-- What the call that is running now has set aside. It is part of `micros` already.
ALTER TABLE stet.questions ADD COLUMN reserved bigint NOT NULL DEFAULT 0 CHECK (reserved >= 0);
ALTER TABLE stet.questions ADD COLUMN calls int NOT NULL DEFAULT 0;

CREATE OR REPLACE FUNCTION stet.reserve_money(question bigint, most bigint, model_name text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE lim stet.limits; at timestamptz;
BEGIN
  IF most IS NULL OR most <= 0 THEN RAISE EXCEPTION 'The amount must be above zero'; END IF;
  IF coalesce(model_name, '') = '' THEN RAISE EXCEPTION 'The model must have a name'; END IF;
  PERFORM pg_catalog.pg_advisory_xact_lock(7381);
  at := clock_timestamp();
  SELECT * INTO STRICT lim FROM stet.limits;
  IF (SELECT coalesce(sum(micros), 0) FROM stet.questions WHERE reserved_at >= date_trunc('month', at, 'UTC')) + most > lim.month_micros
     OR (SELECT coalesce(sum(micros), 0) FROM stet.questions WHERE reserved_at >= date_trunc('day', at, 'UTC')) + most > lim.day_micros
  THEN RETURN false; END IF;
  -- A question that runs past midnight counts in full for the new day, so the new day sees all of its money
  UPDATE stet.questions SET micros = micros + most, reserved = most, calls = calls + 1, model = model_name, reserved_at = at
    WHERE id = question AND outcome IS NULL AND reserved = 0
      AND micros + most <= lim.question_micros AND calls < lim.question_calls;
  RETURN FOUND;
END $$;

-- Replaces what the last call set aside with its real cost. Without a real cost the full amount stays counted.
CREATE FUNCTION stet.settle_call(question bigint, tokens_in int, tokens_out int, cost bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
  IF cost < 0 THEN RAISE EXCEPTION 'A cost cannot be below zero'; END IF;
  UPDATE stet.questions SET micros = micros - reserved + coalesce(cost, reserved), reserved = 0,
    input_tokens = coalesce(input_tokens, 0) + coalesce(tokens_in, 0),
    output_tokens = coalesce(output_tokens, 0) + coalesce(tokens_out, 0)
  WHERE id = question AND reserved > 0;
  IF NOT FOUND AND cost > 0 THEN RAISE EXCEPTION 'No money was set aside for this question'; END IF;
END $$;

-- Closes a question. Money that a call set aside and never settled stays counted.
DROP FUNCTION stet.finish_question(bigint, text, int, int, bigint, int);
CREATE FUNCTION stet.finish_question(question bigint, result text, took int) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = '' AS $$
  UPDATE stet.questions SET outcome = result, milliseconds = took WHERE id = question AND outcome IS NULL
$$;
REVOKE ALL ON FUNCTION stet.settle_call, stet.finish_question FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stet.settle_call, stet.finish_question TO stet_app;
