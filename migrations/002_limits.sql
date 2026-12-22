-- Spending limits, held by the database so that no code path in the application can skip or raise them.
-- Money is counted in millionths of a US dollar, because one answer costs far less than a cent.
CREATE TABLE stet.limits (
  only_row          boolean PRIMARY KEY DEFAULT true CHECK (only_row),
  month_micros      bigint NOT NULL CHECK (month_micros >= 0),
  day_micros        bigint NOT NULL CHECK (day_micros >= 0),
  visitor_questions int NOT NULL CHECK (visitor_questions >= 0),
  day_questions     int NOT NULL CHECK (day_questions >= 0)
);
-- 4 dollars a month, 30 cents a day, 20 questions a day from one visitor, 200 questions a day in total
INSERT INTO stet.limits VALUES (true, 4000000, 300000, 20, 200);

CREATE TABLE stet.questions (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  asked_at      timestamptz NOT NULL DEFAULT now(),
  -- A keyed code that changes every day, never an address. Cleared after two days. The question itself is not kept.
  visitor       text NOT NULL,
  outcome       text,
  model         text,
  input_tokens  int,
  output_tokens int,
  micros        bigint NOT NULL DEFAULT 0 CHECK (micros >= 0),
  milliseconds  int
);
CREATE INDEX questions_asked_at ON stet.questions (asked_at);

CREATE TABLE stet.answers (
  key     text PRIMARY KEY,
  reply   jsonb NOT NULL,
  made_at timestamptz NOT NULL DEFAULT now()
);

-- The application can run these functions but cannot read or change the tables. Each one that checks a limit
-- takes the same lock first, so two questions at the same moment cannot both use the last of the money.
CREATE FUNCTION stet.start_question(visitor_code text) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE lim stet.limits; made bigint; today timestamptz := date_trunc('day', now(), 'UTC');
BEGIN
  PERFORM pg_catalog.pg_advisory_xact_lock(7381);
  SELECT * INTO STRICT lim FROM stet.limits;
  UPDATE stet.questions SET visitor = '' WHERE visitor <> '' AND asked_at < now() - interval '2 days';
  IF (SELECT count(*) FROM stet.questions WHERE asked_at >= today) >= lim.day_questions
     OR (SELECT count(*) FROM stet.questions WHERE asked_at >= today AND visitor = visitor_code) >= lim.visitor_questions
  THEN RETURN NULL; END IF;
  INSERT INTO stet.questions (visitor) VALUES (visitor_code) RETURNING id INTO made;
  RETURN made;
END $$;

-- Sets aside the most that a call could cost, before the call is made. False means: do not call the model.
CREATE FUNCTION stet.reserve_money(question bigint, most bigint, model_name text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE lim stet.limits;
BEGIN
  IF most IS NULL OR most <= 0 THEN RAISE EXCEPTION 'The amount must be above zero'; END IF;
  PERFORM pg_catalog.pg_advisory_xact_lock(7381);
  SELECT * INTO STRICT lim FROM stet.limits;
  IF (SELECT coalesce(sum(micros), 0) FROM stet.questions WHERE asked_at >= date_trunc('month', now(), 'UTC')) + most > lim.month_micros
     OR (SELECT coalesce(sum(micros), 0) FROM stet.questions WHERE asked_at >= date_trunc('day', now(), 'UTC')) + most > lim.day_micros
  THEN RETURN false; END IF;
  UPDATE stet.questions SET micros = most, model = model_name WHERE id = question AND model IS NULL AND outcome IS NULL;
  RETURN FOUND;
END $$;

-- Replaces the amount set aside with the real cost. Without a real cost, the full amount stays counted.
CREATE FUNCTION stet.finish_question(question bigint, result text, tokens_in int, tokens_out int, cost bigint, took int)
RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = '' AS $$
  UPDATE stet.questions SET outcome = result, input_tokens = tokens_in, output_tokens = tokens_out,
    micros = coalesce(cost, micros), milliseconds = took
  WHERE id = question AND outcome IS NULL
$$;

-- The key is made from the exact passages, so only someone who can read them all can find the answer.
CREATE FUNCTION stet.saved_answer(answer_key text) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT reply FROM stet.answers WHERE key = answer_key AND made_at > now() - interval '30 days'
$$;
CREATE FUNCTION stet.save_answer(answer_key text, answer jsonb) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = '' AS $$
  DELETE FROM stet.answers WHERE made_at <= now() - interval '30 days';
  INSERT INTO stet.answers (key, reply) VALUES (answer_key, answer)
    ON CONFLICT (key) DO UPDATE SET reply = excluded.reply, made_at = now()
$$;

REVOKE ALL ON FUNCTION stet.start_question, stet.reserve_money, stet.finish_question, stet.saved_answer, stet.save_answer FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stet.start_question, stet.reserve_money, stet.finish_question, stet.saved_answer, stet.save_answer TO stet_app;
