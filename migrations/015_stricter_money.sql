-- Four gaps that a review found in the limits on money, and one in the access rule for links.

-- The owner can allow more for a day while a measurement runs. The moment at which that ends is set together with it, so
-- the normal limit counts again also when the program was killed.
ALTER TABLE stet.limits ADD raised_day_micros bigint, ADD raised_until timestamptz,
  ADD CHECK ((raised_day_micros IS NULL) = (raised_until IS NULL));

CREATE OR REPLACE FUNCTION stet.reserve_money(question bigint, most bigint, model_name text, leave bigint DEFAULT 0) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE lim stet.limits; at timestamptz; made bigint; a_day bigint;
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
  a_day := CASE WHEN at < lim.raised_until THEN lim.raised_day_micros ELSE lim.day_micros END;
  -- `leave` counts for the day and the month as well. Without that an investigation takes the last money of the day, and
  -- none is left to write its answer.
  IF EXISTS (SELECT 1 FROM stet.calls WHERE question_id = question AND settled_at IS NULL)
     OR (SELECT count(*) FROM stet.calls WHERE question_id = question) >= lim.question_calls
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE question_id = question) + most + leave > lim.question_micros
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE reserved_at >= date_trunc('month', at, 'UTC')) + most + leave > lim.month_micros
     OR (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE reserved_at >= date_trunc('day', at, 'UTC')) + most + leave > a_day
     -- A call that cost more than was set aside proves that the sums are wrong. Then no server spends anything until a
     -- person has looked.
     OR EXISTS (SELECT 1 FROM stet.calls WHERE cost > reserved)
  THEN RETURN NULL; END IF;
  INSERT INTO stet.calls (question_id, model, reserved_at, reserved) VALUES (question, model_name, at, most) RETURNING id INTO made;
  RETURN made;
END $$;

-- "Repeats" is proven by two sentences, so both must be readable
DROP POLICY both_readable ON stet.links;
CREATE POLICY both_readable ON stet.links FOR SELECT TO stet_app USING (
  workspace_id = (SELECT stet.current_workspace_id())
  AND EXISTS (SELECT 1 FROM stet.documents d WHERE d.id = from_document)
  AND EXISTS (SELECT 1 FROM stet.documents d WHERE d.id = to_document)
  AND EXISTS (SELECT 1 FROM stet.passages p WHERE p.id = passage_id)
  AND (other_passage IS NULL OR EXISTS (SELECT 1 FROM stet.passages p WHERE p.id = other_passage)));
