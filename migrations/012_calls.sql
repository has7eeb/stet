-- One row for each call to a paid model, with its own money and its own time. Before this, a question held one sum for
-- all of its calls, so a question that ran past midnight moved yesterday's money into today, and a late report about one
-- call could close the next one.
CREATE TABLE stet.calls (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  question_id   bigint NOT NULL REFERENCES stet.questions,
  model         text NOT NULL CHECK (model <> ''),
  reserved_at   timestamptz NOT NULL,
  -- The most that the call could cost. It counts in full until the real cost is known, and for ever if it never is.
  reserved      bigint NOT NULL CHECK (reserved > 0),
  cost          bigint CHECK (cost >= 0),
  settled_at    timestamptz,
  input_tokens  int,
  output_tokens int
);
CREATE INDEX calls_question ON stet.calls (question_id);
CREATE INDEX calls_reserved_at ON stet.calls (reserved_at);

-- carry over: a question with a call that never reported back keeps it open, so nothing more can be spent on it
INSERT INTO stet.calls (question_id, model, reserved_at, reserved, cost, settled_at, input_tokens, output_tokens)
SELECT id, model, coalesce(reserved_at, asked_at), greatest(micros, 1), CASE WHEN done THEN micros END,
       CASE WHEN done THEN coalesce(reserved_at, asked_at) END, input_tokens, output_tokens
FROM (SELECT *, outcome IS NOT NULL OR (reserved = 0 AND calls > 0) AS done FROM stet.questions) q
WHERE coalesce(model, '') <> '' ORDER BY id;

ALTER TABLE stet.questions DROP COLUMN model, DROP COLUMN input_tokens, DROP COLUMN output_tokens,
  DROP COLUMN micros, DROP COLUMN reserved, DROP COLUMN calls, DROP COLUMN reserved_at;

-- The day of a question is the day after the wait for the lock, not the day on which the wait began
CREATE OR REPLACE FUNCTION stet.start_question(visitor_code text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE lim stet.limits; made bigint; at timestamptz; today timestamptz;
BEGIN
  -- With any other level the sums below could miss what somebody else has just been given
  IF current_setting('transaction_isolation') <> 'read committed' THEN RAISE EXCEPTION 'Limits need READ COMMITTED'; END IF;
  PERFORM pg_catalog.pg_advisory_xact_lock(7381);
  at := clock_timestamp();
  today := date_trunc('day', at, 'UTC');
  SELECT * INTO STRICT lim FROM stet.limits;
  UPDATE stet.questions SET visitor = '' WHERE visitor <> '' AND asked_at < at - interval '2 days';
  IF (SELECT count(*) FROM stet.questions WHERE asked_at >= today) >= lim.day_questions
     OR (SELECT count(*) FROM stet.questions WHERE asked_at >= today AND visitor = visitor_code) >= lim.visitor_questions
  THEN RETURN NULL; END IF;
  INSERT INTO stet.questions (visitor, asked_at) VALUES (visitor_code, at) RETURNING id INTO made;
  RETURN made;
END $$;

-- Sets aside the most that one call could cost and gives the call a number. No number means: do not call the model.
-- `leave` is money that this question will still need, for example to write the answer after an investigation.
DROP FUNCTION stet.reserve_money(bigint, bigint, text);
CREATE FUNCTION stet.reserve_money(question bigint, most bigint, model_name text, leave bigint DEFAULT 0) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE lim stet.limits; at timestamptz; made bigint;
BEGIN
  IF current_setting('transaction_isolation') <> 'read committed' THEN RAISE EXCEPTION 'Limits need READ COMMITTED'; END IF;
  IF most IS NULL OR most <= 0 THEN RAISE EXCEPTION 'The amount must be above zero'; END IF;
  IF leave IS NULL OR leave < 0 THEN RAISE EXCEPTION 'The amount to leave cannot be below zero'; END IF;
  IF coalesce(model_name, '') = '' THEN RAISE EXCEPTION 'The model must have a name'; END IF;
  PERFORM pg_catalog.pg_advisory_xact_lock(7381);
  at := clock_timestamp();
  SELECT * INTO STRICT lim FROM stet.limits;
  IF NOT EXISTS (SELECT 1 FROM stet.questions WHERE id = question AND outcome IS NULL)
     OR EXISTS (SELECT 1 FROM stet.calls WHERE question_id = question AND settled_at IS NULL)
     OR (SELECT count(*) FROM stet.calls WHERE question_id = question) >= lim.question_calls
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE question_id = question) + most + leave > lim.question_micros
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE reserved_at >= date_trunc('month', at, 'UTC')) + most > lim.month_micros
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE reserved_at >= date_trunc('day', at, 'UTC')) + most > lim.day_micros
  THEN RETURN NULL; END IF;
  INSERT INTO stet.calls (question_id, model, reserved_at, reserved) VALUES (question, model_name, at, most) RETURNING id INTO made;
  RETURN made;
END $$;

-- Replaces what a call set aside with its real cost, once. A real cost above the amount set aside is recorded in full.
DROP FUNCTION stet.settle_call(bigint, int, int, bigint);
CREATE FUNCTION stet.settle_call(call bigint, tokens_in int, tokens_out int, real_cost bigint) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
  IF real_cost < 0 THEN RAISE EXCEPTION 'A cost cannot be below zero'; END IF;
  UPDATE stet.calls SET cost = real_cost, input_tokens = tokens_in, output_tokens = tokens_out, settled_at = clock_timestamp()
    WHERE id = call AND settled_at IS NULL;
  IF NOT FOUND AND NOT EXISTS (SELECT 1 FROM stet.calls WHERE id = call) THEN
    RAISE EXCEPTION 'No money was set aside for this call';
  END IF;
END $$;

REVOKE ALL ON FUNCTION stet.reserve_money, stet.settle_call FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stet.reserve_money, stet.settle_call TO stet_app;
