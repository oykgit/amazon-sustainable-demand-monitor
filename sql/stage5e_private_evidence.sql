-- Requires Stage 5D migration. Creates DISARMED-only state and no provider records.
BEGIN;
CREATE SCHEMA stage5e;
REVOKE ALL ON SCHEMA stage5e FROM PUBLIC;
CREATE TABLE stage5e.policy (
 id integer PRIMARY KEY CHECK(id=1),
 approved boolean NOT NULL DEFAULT false,
 terms_reference text,
 renewal_at timestamptz,
 authorized_until timestamptz,
 evidence_until timestamptz,
 last_purge_at timestamptz
);
INSERT INTO stage5e.policy(id) VALUES(1);
CREATE TABLE stage5e.evidence (
 id integer PRIMARY KEY CHECK(id=1),
 collected_at timestamptz NOT NULL,
 expires_at timestamptz NOT NULL CHECK(expires_at>collected_at),
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object' AND octet_length(payload::text)<=12000)
);
REVOKE ALL ON TABLE stage5e.policy,stage5e.evidence FROM PUBLIC,monitor_ingestion,monitor_reader;
CREATE FUNCTION stage5e.policy_ok() RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT 1 FROM stage5e.policy WHERE id=1 AND approved
  AND length(trim(terms_reference)) BETWEEN 1 AND 300
  AND authorized_until>clock_timestamp()
  AND authorized_until<=renewal_at-interval '1 day'
  AND evidence_until>clock_timestamp()+interval '60 seconds'
  AND evidence_until<=renewal_at-interval '1 day'
  AND last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp());
$$;
CREATE FUNCTION stage5e.claim() RETURNS timestamptz
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE d timestamptz; lock_id integer;
BEGIN
 SELECT id INTO lock_id FROM stage5e.policy WHERE id=1 FOR UPDATE;
 IF NOT stage5e.policy_ok() THEN RETURN NULL; END IF;
 IF NOT EXISTS(SELECT 1 FROM stage5d.control c,stage5e.policy p WHERE c.id=1 AND p.id=1
       AND c.expires_at<=p.authorized_until AND c.expires_at<=p.evidence_until-interval '60 seconds')
 THEN RETURN NULL; END IF;
 d:=stage5d.claim();
 RETURN d;
END $$;
CREATE FUNCTION stage5e.can_dispatch(expected text) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT stage5e.policy_ok() AND stage5d.can_dispatch(expected);
$$;
CREATE FUNCTION stage5e.record_root(actual integer) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT CASE WHEN stage5e.policy_ok() THEN stage5d.record_root(actual) ELSE false END;
$$;
CREATE FUNCTION stage5e.finish_with_evidence(actual integer,payload jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE deadline timestamptz; stamp timestamptz; lock_id integer;
BEGIN
 SELECT id INTO lock_id FROM stage5e.policy WHERE id=1 FOR UPDATE;
 IF NOT stage5e.policy_ok() OR payload IS NULL OR jsonb_typeof(payload)<>'object'
    OR octet_length(payload::text)>12000 OR payload->>'mode' IS DISTINCT FROM 'PRIVATE_CATEGORY_VERIFICATION'
    OR payload->>'market' IS DISTINCT FROM 'UK' OR payload->>'registry_approved' IS DISTINCT FROM 'false'
    OR jsonb_typeof(payload->'matches') IS DISTINCT FROM 'array'
    OR jsonb_typeof(payload->'withheld') IS DISTINCT FROM 'array'
 THEN RETURN false; END IF;
 stamp:=clock_timestamp();
 SELECT least(evidence_until,stamp+interval '24 hours') INTO deadline FROM stage5e.policy WHERE id=1;
 IF deadline<=stamp THEN RETURN false; END IF;
 IF NOT stage5d.finish(actual) THEN RETURN false; END IF;
 INSERT INTO stage5e.evidence(id,collected_at,expires_at,payload) VALUES(1,stamp,deadline,payload);
 RETURN true;
END $$;
CREATE FUNCTION stage5e.block() RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT stage5d.block();
$$;
CREATE FUNCTION stage5e.purge_expired() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE n integer; lock_id integer;
BEGIN
 SELECT id INTO lock_id FROM stage5e.policy WHERE id=1 FOR UPDATE;
 DELETE FROM stage5e.evidence e WHERE e.expires_at<=clock_timestamp()
  OR NOT EXISTS(SELECT 1 FROM stage5e.policy p WHERE p.id=1 AND p.approved
    AND p.evidence_until>clock_timestamp() AND p.renewal_at-interval '1 day'>clock_timestamp());
 GET DIAGNOSTICS n=ROW_COUNT;
 UPDATE stage5e.policy SET last_purge_at=clock_timestamp() WHERE id=1;
 RETURN n;
END $$;
CREATE FUNCTION stage5e.read_private_evidence() RETURNS TABLE(collected_at timestamptz,expires_at timestamptz,payload jsonb)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT e.collected_at,e.expires_at,e.payload FROM stage5e.evidence e,stage5e.policy p
 WHERE e.id=1 AND p.id=1 AND p.approved AND e.expires_at>clock_timestamp()
   AND p.evidence_until>clock_timestamp() AND p.renewal_at-interval '1 day'>clock_timestamp();
$$;
REVOKE ALL ON FUNCTION stage5e.policy_ok(),stage5e.claim(),stage5e.can_dispatch(text),stage5e.record_root(integer),stage5e.finish_with_evidence(integer,jsonb),stage5e.block(),stage5e.purge_expired(),stage5e.read_private_evidence() FROM PUBLIC;
-- New wrapper is the sole ordinary-role entry to the one-time Stage 5D ledger.
REVOKE EXECUTE ON FUNCTION stage5d.claim(),stage5d.can_dispatch(text),stage5d.record_root(integer),stage5d.finish(integer),stage5d.block() FROM monitor_ingestion;
GRANT USAGE ON SCHEMA stage5e TO monitor_ingestion,monitor_reader;
GRANT EXECUTE ON FUNCTION stage5e.claim(),stage5e.can_dispatch(text),stage5e.record_root(integer),stage5e.finish_with_evidence(integer,jsonb),stage5e.block(),stage5e.purge_expired() TO monitor_ingestion;
GRANT EXECUTE ON FUNCTION stage5e.read_private_evidence() TO monitor_reader;
COMMIT;
