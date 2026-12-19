-- Additive, disarmed final-stage pilot. No writes to any earlier schema.
BEGIN;
CREATE SCHEMA stage5p;
REVOKE ALL ON SCHEMA stage5p FROM PUBLIC;
CREATE TABLE stage5p.policy(
 id integer PRIMARY KEY CHECK(id=1), state text NOT NULL DEFAULT 'DISARMED' CHECK(state IN ('DISARMED','ARMED','PAUSED')),
 approved boolean NOT NULL DEFAULT false, cost_reviewed boolean NOT NULL DEFAULT false,
 prior_reviewed boolean NOT NULL DEFAULT false, terms_reference text, renewal_at timestamptz,
 starts_at timestamptz, ends_at timestamptz, balance_attested integer CHECK(balance_attested>=252),
 email_approved boolean NOT NULL DEFAULT false, last_purge_at timestamptz,
 CHECK(ends_at IS NULL OR (starts_at IS NOT NULL AND ends_at>starts_at AND ends_at<=starts_at+interval '7 days'))
);
INSERT INTO stage5p.policy(id) VALUES(1);
CREATE TABLE stage5p.runs(
 day date PRIMARY KEY, state text NOT NULL CHECK(state IN ('CLAIMED','COMPLETE','BLOCKED')),
 reserved integer NOT NULL DEFAULT 36 CHECK(reserved=36), dispatched integer NOT NULL DEFAULT 0 CHECK(dispatched BETWEEN 0 AND 4),
 settled integer NOT NULL DEFAULT 0 CHECK(settled BETWEEN 0 AND dispatched),
 claimed_at timestamptz NOT NULL, deadline timestamptz NOT NULL, finished_at timestamptz, evidence_until timestamptz
);
CREATE TABLE stage5p.attempts(
 day date NOT NULL REFERENCES stage5p.runs(day), step integer NOT NULL CHECK(step BETWEEN 1 AND 4),
 planned integer NOT NULL CHECK((step<=3 AND planned=10) OR (step=4 AND planned BETWEEN 1 AND 6)),
 dispatched_at timestamptz NOT NULL, settled_at timestamptz, actual integer CHECK(actual>=0),
 accepted boolean, reason text CHECK(reason IN ('ENVELOPE_ACCEPTED','RESPONSE_REJECTED')),
 PRIMARY KEY(day,step), CHECK(settled_at IS NOT NULL OR (actual IS NULL AND accepted IS NULL AND reason IS NULL)),
 CHECK(accepted IS DISTINCT FROM true OR (actual IS NOT NULL AND actual=planned AND reason='ENVELOPE_ACCEPTED'))
);
CREATE TABLE stage5p.evidence(
 id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY, day date NOT NULL REFERENCES stage5p.runs(day),
 family text NOT NULL CHECK(family IN ('cleaning_brush','drawer_organiser','storage_basket')),
 result_code text NOT NULL CHECK(result_code IN ('MISSING_PRODUCT','IDENTITY_HOLD','ADULT_STATUS_HOLD','VARIANT_OR_REDIRECT_HOLD','RISK_HOLD','METADATA_HOLD','FAMILY_HOLD','DEMAND_PROXY_HOLD','PRICE_OR_COMPETITION_HOLD','HISTORY_OR_REFERENCE_HOLD','PRELIMINARY_DEMAND_REVIEW')),
 asin text CHECK(asin ~ '^[A-Z0-9]{10}$'), months integer, signal_months integer, price_pence integer, offer_count integer, cost_ceiling_pence integer,
 collected_at timestamptz NOT NULL, expires_at timestamptz NOT NULL CHECK(expires_at>collected_at),
 UNIQUE(day,asin),
 CHECK((result_code='PRELIMINARY_DEMAND_REVIEW' AND asin IS NOT NULL AND months IS NOT NULL AND months=12
 AND signal_months IS NOT NULL AND signal_months BETWEEN 10 AND 12 AND price_pence IS NOT NULL AND price_pence BETWEEN 500 AND 3000
 AND offer_count IS NOT NULL AND offer_count BETWEEN 1 AND 1000 AND cost_ceiling_pence IS NOT NULL AND cost_ceiling_pence=price_pence*40/100-100)
 OR (result_code<>'PRELIMINARY_DEMAND_REVIEW' AND asin IS NULL AND months IS NULL AND signal_months IS NULL AND price_pence IS NULL AND offer_count IS NULL AND cost_ceiling_pence IS NULL))
);
CREATE TABLE stage5p.outbox(
 day date PRIMARY KEY, state text NOT NULL CHECK(state IN ('CLAIMED','ACCEPTED','UNCONFIRMED')),
 claimed_at timestamptz NOT NULL, settled_at timestamptz
);
REVOKE ALL ON ALL TABLES IN SCHEMA stage5p FROM PUBLIC,monitor_ingestion,monitor_reader;
CREATE FUNCTION stage5p.ready(until_at timestamptz) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT 1 FROM stage5p.policy p CROSS JOIN stage5o.session o
 WHERE p.id=1 AND o.id=1 AND p.state='ARMED' AND p.approved AND p.cost_reviewed AND p.prior_reviewed
 AND p.balance_attested>=252 AND length(trim(p.terms_reference)) BETWEEN 1 AND 300
 AND p.starts_at<=clock_timestamp() AND p.ends_at>=until_at AND p.ends_at<=p.starts_at+interval '7 days'
 AND p.renewal_at-interval '1 day'>=p.ends_at
 AND until_at>clock_timestamp() AND until_at<=clock_timestamp()+interval '15 minutes'
 AND o.state='COMPLETE' AND o.approved AND o.end_reason='FINISHED_REVIEW_REQUIRED'
 AND o.dispatched=4 AND o.settled=4 AND o.reserved=36 AND o.claimed_at<=o.finished_at AND o.finished_at<=o.expires_at
 AND o.evidence_until<=clock_timestamp() AND o.last_purge_at>=o.evidence_until
 AND (SELECT count(*) FROM stage5o.attempts)=4
 AND (SELECT sum(actual) FROM stage5o.attempts)=36
 AND NOT EXISTS(SELECT 1 FROM stage5o.attempts a WHERE a.accepted IS DISTINCT FROM true OR a.actual IS DISTINCT FROM a.planned OR a.reason IS DISTINCT FROM 'ENVELOPE_ACCEPTED' OR a.settled_at IS NULL OR a.dispatched_at>a.settled_at OR a.dispatched_at<o.claimed_at OR a.settled_at>o.finished_at)
 AND NOT EXISTS(SELECT 1 FROM stage5e.evidence) AND NOT EXISTS(SELECT 1 FROM stage5k.evidence)
 AND NOT EXISTS(SELECT 1 FROM stage5l.evidence) AND NOT EXISTS(SELECT 1 FROM stage5n.evidence) AND NOT EXISTS(SELECT 1 FROM stage5o.evidence)
 AND NOT EXISTS(SELECT 1 FROM stage5p.evidence e WHERE e.expires_at<=clock_timestamp())
 AND NOT EXISTS(SELECT 1 FROM (VALUES(p.last_purge_at),(o.last_purge_at),
 ((SELECT last_purge_at FROM stage5e.policy WHERE id=1)),((SELECT last_purge_at FROM stage5k.session WHERE id=1)),
 ((SELECT last_purge_at FROM stage5l.session WHERE id=1)),((SELECT last_purge_at FROM stage5n.session WHERE id=1))) AS checks(stamp)
 WHERE stamp IS NULL OR stamp>clock_timestamp() OR stamp+interval '30 minutes'<until_at+interval '1 minute'));
$$;
CREATE FUNCTION stage5p.claim() RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE stamp timestamptz; due timestamptz; today date; p stage5p.policy%ROWTYPE;
BEGIN
 SELECT * INTO p FROM stage5p.policy WHERE id=1 FOR UPDATE;
 stamp:=clock_timestamp(); today:=(stamp AT TIME ZONE 'UTC')::date;
 due:=least(stamp+interval '15 minutes',p.ends_at,((today+1)::timestamp AT TIME ZONE 'UTC'));
 IF due IS NULL OR due<stamp+interval '7 minutes' OR NOT stage5p.ready(due)
 OR EXISTS(SELECT 1 FROM stage5p.runs WHERE day=today OR state<>'COMPLETE')
 OR (SELECT count(*) FROM stage5p.runs)>=7 OR (SELECT COALESCE(sum(reserved),0) FROM stage5p.runs)>216 THEN RETURN NULL; END IF;
 INSERT INTO stage5p.runs(day,state,claimed_at,deadline) VALUES(today,'CLAIMED',stamp,due);
 RETURN jsonb_build_object('day',today,'deadline',due-interval '60 seconds');
END $$;
CREATE FUNCTION stage5p.authorize_send(run_day date,request_step integer,planned_cost integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE r stage5p.runs%ROWTYPE;
BEGIN
 IF run_day IS NULL OR request_step IS NULL OR planned_cost IS NULL OR NOT ((request_step BETWEEN 1 AND 3 AND planned_cost=10) OR (request_step=4 AND planned_cost BETWEEN 1 AND 6)) THEN RETURN false; END IF;
 PERFORM id FROM stage5p.policy WHERE id=1 FOR UPDATE;
 SELECT * INTO r FROM stage5p.runs WHERE day=run_day FOR UPDATE;
 IF NOT FOUND OR r.state<>'CLAIMED' OR r.dispatched<>r.settled OR request_step<>r.settled+1
 OR r.deadline<=clock_timestamp()+interval '90 seconds' OR NOT stage5p.ready(r.deadline) THEN RETURN false; END IF;
 UPDATE stage5p.runs SET dispatched=request_step WHERE day=run_day;
 INSERT INTO stage5p.attempts(day,step,planned,dispatched_at) VALUES(run_day,request_step,planned_cost,clock_timestamp());
 RETURN true;
END $$;
CREATE FUNCTION stage5p.settle(run_day date,request_step integer,reported_actual integer,is_accepted boolean,outcome text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF run_day IS NULL OR request_step IS NULL OR request_step NOT BETWEEN 1 AND 4 OR is_accepted IS NULL OR (reported_actual IS NOT NULL AND reported_actual<0)
 OR outcome IS NULL OR (is_accepted AND (reported_actual IS NULL OR outcome<>'ENVELOPE_ACCEPTED' OR NOT EXISTS(SELECT 1 FROM stage5p.attempts WHERE day=run_day AND step=request_step AND planned=reported_actual)))
 OR (NOT is_accepted AND outcome<>'RESPONSE_REJECTED') THEN RETURN false; END IF;
 PERFORM id FROM stage5p.policy WHERE id=1 FOR UPDATE;
 UPDATE stage5p.runs SET settled=request_step,state=CASE WHEN is_accepted THEN 'CLAIMED' ELSE 'BLOCKED' END,
 finished_at=CASE WHEN is_accepted THEN NULL ELSE clock_timestamp() END
 WHERE day=run_day AND state='CLAIMED' AND dispatched=request_step AND settled=request_step-1;
 IF NOT FOUND THEN RETURN false; END IF;
 UPDATE stage5p.attempts SET settled_at=clock_timestamp(),actual=reported_actual,accepted=is_accepted,reason=outcome WHERE day=run_day AND step=request_step AND settled_at IS NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'SETTLEMENT_INCONSISTENT'; END IF;
 RETURN true;
END $$;
CREATE FUNCTION stage5p.block(run_day date) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 PERFORM id FROM stage5p.policy WHERE id=1 FOR UPDATE;
 UPDATE stage5p.runs SET state='BLOCKED',finished_at=clock_timestamp() WHERE day=run_day AND state='CLAIMED';
 RETURN FOUND;
END $$;
CREATE FUNCTION stage5p.finish(run_day date,results jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE p stage5p.policy%ROWTYPE; r stage5p.runs%ROWTYPE; entry jsonb; stamp timestamptz; expiry timestamptz; k text;
 keys text[]:=ARRAY['family','result_code','asin','months','signal_months','price_pence','offer_count','cost_ceiling_pence'];
BEGIN
 SELECT * INTO p FROM stage5p.policy WHERE id=1 FOR UPDATE;
 SELECT * INTO r FROM stage5p.runs WHERE day=run_day FOR UPDATE;
 IF NOT FOUND OR r.state<>'CLAIMED' OR r.dispatched<>r.settled OR r.settled NOT IN (3,4)
 OR (SELECT count(*) FROM stage5p.attempts WHERE day=run_day AND accepted AND actual=planned AND settled_at IS NOT NULL)<>r.settled
 OR NOT stage5p.ready(r.deadline) OR results IS NULL OR jsonb_typeof(results)<>'array' OR octet_length(results::text)>4000 THEN RETURN false; END IF;
 IF jsonb_array_length(results)<>COALESCE((SELECT planned FROM stage5p.attempts WHERE day=run_day AND step=4),0) THEN RETURN false; END IF;
 FOR entry IN SELECT value FROM jsonb_array_elements(results) LOOP
   IF jsonb_typeof(entry)<>'object' OR NOT(entry ?& keys) OR (entry-keys)<>'{}'::jsonb
   OR jsonb_typeof(entry->'family')<>'string' OR jsonb_typeof(entry->'result_code')<>'string'
   OR jsonb_typeof(entry->'asin') NOT IN ('string','null')
   OR (entry->>'asin' IS NOT NULL AND entry->>'asin' !~ '^[A-Z0-9]{10}$') THEN RETURN false; END IF;
   FOREACH k IN ARRAY keys[4:8] LOOP
     IF jsonb_typeof(entry->k) NOT IN ('number','null') OR (entry->>k IS NOT NULL AND entry->>k !~ '^[0-9]{1,5}$') THEN RETURN false; END IF;
   END LOOP;
 END LOOP;
 IF EXISTS(SELECT 1 FROM jsonb_array_elements(results) e GROUP BY e->>'family' HAVING count(*)>2) THEN RETURN false; END IF;
 stamp:=clock_timestamp();expiry:=least(stamp+interval '2 hours',p.ends_at,p.renewal_at-interval '1 day');
 IF expiry<=stamp THEN RETURN false; END IF;
 INSERT INTO stage5p.evidence(day,family,result_code,asin,months,signal_months,price_pence,offer_count,cost_ceiling_pence,collected_at,expires_at)
 SELECT run_day,x.family,x.result_code,x.asin,x.months,x.signal_months,x.price_pence,x.offer_count,x.cost_ceiling_pence,stamp,expiry
 FROM jsonb_to_recordset(results) AS x(family text,result_code text,asin text,months integer,signal_months integer,price_pence integer,offer_count integer,cost_ceiling_pence integer);
 UPDATE stage5p.runs SET state='COMPLETE',finished_at=stamp,evidence_until=expiry WHERE day=run_day;
 RETURN true;
END $$;
CREATE FUNCTION stage5p.purge() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE n integer;
BEGIN
 PERFORM id FROM stage5p.policy WHERE id=1 FOR UPDATE;
 DELETE FROM stage5p.evidence e WHERE e.expires_at<=clock_timestamp() OR NOT EXISTS(
 SELECT 1 FROM stage5p.policy p JOIN stage5p.runs r ON r.day=e.day WHERE p.id=1 AND p.approved AND p.state='ARMED'
 AND p.ends_at>clock_timestamp() AND p.renewal_at-interval '1 day'>clock_timestamp()
 AND r.state='COMPLETE' AND r.evidence_until>clock_timestamp());
 GET DIAGNOSTICS n=ROW_COUNT;
 UPDATE stage5p.policy SET last_purge_at=clock_timestamp() WHERE id=1;
 RETURN n;
END $$;
CREATE FUNCTION stage5p.private_evidence() RETURNS SETOF stage5p.evidence
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT e.* FROM stage5p.evidence e JOIN stage5p.runs r ON r.day=e.day CROSS JOIN stage5p.policy p
 WHERE p.id=1 AND p.approved AND p.state='ARMED' AND p.ends_at>clock_timestamp() AND p.renewal_at-interval '1 day'>clock_timestamp()
 AND r.state='COMPLETE' AND r.evidence_until>clock_timestamp() AND e.expires_at>clock_timestamp();
$$;
CREATE FUNCTION stage5p.dashboard() RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('policy_state',CASE WHEN p.state='ARMED' AND p.ends_at<=clock_timestamp() THEN 'EXPIRED' ELSE p.state END,
 'ends_at',p.ends_at,'runs',(SELECT count(*) FROM stage5p.runs),'known_tokens',(SELECT COALESCE(sum(actual),0) FROM stage5p.attempts),
 'verified_opportunities',0,
 'history',COALESCE((SELECT jsonb_agg(x ORDER BY x.day DESC) FROM (SELECT r.day,r.state,r.dispatched,r.settled,
 (SELECT COALESCE(sum(actual),0) FROM stage5p.attempts a WHERE a.day=r.day) AS known_tokens,
 (SELECT count(*) FROM stage5p.attempts a WHERE a.day=r.day AND (a.actual IS NULL OR a.accepted IS DISTINCT FROM true)) AS unresolved_or_rejected
 FROM stage5p.runs r ORDER BY day DESC LIMIT 7) x),'[]'::jsonb),
 'evidence',COALESCE((SELECT jsonb_agg(x ORDER BY x.family,x.id) FROM stage5p.private_evidence() x),'[]'::jsonb),
 'email',COALESCE((SELECT jsonb_agg(x ORDER BY x.day DESC) FROM (SELECT day,state FROM stage5p.outbox ORDER BY day DESC LIMIT 7) x),'[]'::jsonb))
 FROM stage5p.policy p WHERE p.id=1;
$$;
CREATE FUNCTION stage5p.email_claim() RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE today date; stamp timestamptz; p stage5p.policy%ROWTYPE;
BEGIN
 SELECT * INTO p FROM stage5p.policy WHERE id=1 FOR UPDATE;
 stamp:=clock_timestamp();today:=(stamp AT TIME ZONE 'UTC')::date;
 IF NOT p.email_approved OR NOT p.approved OR p.state<>'ARMED' OR p.starts_at IS NULL OR p.ends_at IS NULL OR p.renewal_at IS NULL OR NOT(stamp>=p.starts_at AND stamp<p.ends_at AND stamp<p.renewal_at-interval '1 day')
 OR EXISTS(SELECT 1 FROM stage5p.outbox WHERE day=today OR state<>'ACCEPTED') OR (SELECT count(*) FROM stage5p.outbox)>=7 THEN RETURN NULL; END IF;
 INSERT INTO stage5p.outbox(day,state,claimed_at) VALUES(today,'CLAIMED',stamp);
 RETURN jsonb_build_object('day',today,'state',COALESCE((SELECT state FROM stage5p.runs WHERE day=today),'NO_RUN'),
 'requests',COALESCE((SELECT dispatched FROM stage5p.runs WHERE day=today),0),
 'known_tokens',(SELECT COALESCE(sum(actual),0) FROM stage5p.attempts WHERE day=today),
 'unresolved',(SELECT count(*) FROM stage5p.attempts WHERE day=today AND (actual IS NULL OR accepted IS DISTINCT FROM true)),
 'screened',(SELECT count(*) FROM stage5p.private_evidence() WHERE day=today),
 'preliminary',(SELECT count(*) FROM stage5p.private_evidence() WHERE day=today AND result_code='PRELIMINARY_DEMAND_REVIEW'),
 'seven_day_runs',(SELECT count(*) FROM stage5p.runs WHERE day BETWEEN today-6 AND today),
 'seven_day_tokens',(SELECT COALESCE(sum(actual),0) FROM stage5p.attempts WHERE day BETWEEN today-6 AND today),
 'seven_day_unresolved',(SELECT count(*) FROM stage5p.attempts WHERE day BETWEEN today-6 AND today AND (actual IS NULL OR accepted IS DISTINCT FROM true)));
END $$;
CREATE FUNCTION stage5p.email_settle(run_day date,is_accepted boolean) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF run_day IS NULL OR is_accepted IS NULL THEN RETURN false; END IF;
 PERFORM id FROM stage5p.policy WHERE id=1 FOR UPDATE;
 UPDATE stage5p.outbox SET state=CASE WHEN is_accepted THEN 'ACCEPTED' ELSE 'UNCONFIRMED' END,settled_at=clock_timestamp() WHERE day=run_day AND state='CLAIMED';
 RETURN FOUND;
END $$;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA stage5p FROM PUBLIC,monitor_ingestion,monitor_reader;
GRANT USAGE ON SCHEMA stage5p TO monitor_ingestion,monitor_reader;
GRANT EXECUTE ON FUNCTION stage5p.claim(),stage5p.authorize_send(date,integer,integer),stage5p.settle(date,integer,integer,boolean,text),stage5p.block(date),stage5p.finish(date,jsonb),stage5p.purge(),stage5p.email_claim(),stage5p.email_settle(date,boolean) TO monitor_ingestion;
GRANT EXECUTE ON FUNCTION stage5p.dashboard() TO monitor_reader;
COMMIT;
