-- DISARMED migration proposal; run only on disposable CI until separately approved.
BEGIN;
CREATE SCHEMA stage5d;
REVOKE ALL ON SCHEMA stage5d FROM PUBLIC;
CREATE TABLE stage5d.control (
  id integer PRIMARY KEY CHECK(id=1),
  state text NOT NULL CHECK(state IN ('DISARMED','ARMED','CLAIMED','ROOT_OK','COMPLETE','BLOCKED')),
  expires_at timestamptz,
  cost_reviewed boolean NOT NULL DEFAULT false,
  terms_reviewed boolean NOT NULL DEFAULT false,
  initial_balance_attested integer CHECK(initial_balance_attested>=2),
  reserved integer NOT NULL DEFAULT 0 CHECK(reserved IN (0,2)),
  first_actual integer CHECK(first_actual BETWEEN 0 AND 1),
  second_actual integer CHECK(second_actual BETWEEN 0 AND 1),
  claimed_at timestamptz,
  finished_at timestamptz
);
INSERT INTO stage5d.control(id,state) VALUES(1,'DISARMED');
REVOKE ALL ON TABLE stage5d.control FROM PUBLIC, monitor_ingestion;
CREATE FUNCTION stage5d.claim() RETURNS timestamptz
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE deadline timestamptz;
BEGIN
  UPDATE stage5d.control SET state='CLAIMED', reserved=2, claimed_at=clock_timestamp()
  WHERE id=1 AND state='ARMED' AND reserved=0 AND claimed_at IS NULL
    AND cost_reviewed AND terms_reviewed AND initial_balance_attested>=2
    AND expires_at>clock_timestamp()+interval '60 seconds'
    AND expires_at<=clock_timestamp()+interval '24 hours'
  RETURNING expires_at INTO deadline;
  RETURN deadline;
END $$;
CREATE FUNCTION stage5d.can_dispatch(expected text) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
  SELECT EXISTS(SELECT 1 FROM stage5d.control WHERE id=1 AND state=expected
    AND expected IN ('CLAIMED','ROOT_OK') AND reserved=2
    AND expires_at>clock_timestamp() AND cost_reviewed AND terms_reviewed);
$$;
CREATE FUNCTION stage5d.record_root(actual integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
  IF actual IS NULL OR actual NOT BETWEEN 0 AND 1 THEN RETURN false; END IF;
  UPDATE stage5d.control SET state='ROOT_OK', first_actual=actual
  WHERE id=1 AND state='CLAIMED' AND reserved=2 AND expires_at>clock_timestamp()+interval '30 seconds';
  RETURN FOUND;
END $$;
CREATE FUNCTION stage5d.finish(actual integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
  IF actual IS NULL OR actual NOT BETWEEN 0 AND 1 THEN RETURN false; END IF;
  UPDATE stage5d.control SET state='COMPLETE',second_actual=actual,finished_at=clock_timestamp()
  WHERE id=1 AND state='ROOT_OK' AND reserved=2 AND expires_at>clock_timestamp();
  RETURN FOUND;
END $$;
CREATE FUNCTION stage5d.block() RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
  UPDATE stage5d.control SET state='BLOCKED',finished_at=clock_timestamp()
  WHERE id=1 AND state IN ('CLAIMED','ROOT_OK');
  RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION stage5d.claim(), stage5d.can_dispatch(text), stage5d.record_root(integer), stage5d.finish(integer), stage5d.block() FROM PUBLIC;
GRANT USAGE ON SCHEMA stage5d TO monitor_ingestion;
GRANT EXECUTE ON FUNCTION stage5d.claim(), stage5d.can_dispatch(text), stage5d.record_root(integer), stage5d.finish(integer), stage5d.block() TO monitor_ingestion;
COMMIT;
