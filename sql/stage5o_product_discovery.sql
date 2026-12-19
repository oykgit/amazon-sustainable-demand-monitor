-- Stage 5O disarmed-only migration. Preserve every prior ledger, including Stage 5L.
BEGIN;
CREATE SCHEMA stage5o;
REVOKE ALL ON SCHEMA stage5o FROM PUBLIC;
CREATE TABLE stage5o.session (
 id integer PRIMARY KEY CHECK(id=1),
 state text NOT NULL CHECK(state IN ('DISARMED','ARMED','CLAIMED','COMPLETE','BLOCKED')),
 approved boolean NOT NULL DEFAULT false,
 prior_reviewed boolean NOT NULL DEFAULT false,
 cost_reviewed boolean NOT NULL DEFAULT false,
 terms_reference text,
 renewal_at timestamptz,
 expires_at timestamptz,
 evidence_until timestamptz,
 last_purge_at timestamptz,
 balance_attested integer CHECK(balance_attested>=36),
 reserved integer NOT NULL DEFAULT 0 CHECK(reserved IN (0,36)),
 dispatched integer NOT NULL DEFAULT 0 CHECK(dispatched BETWEEN 0 AND 4),
 settled integer NOT NULL DEFAULT 0 CHECK(settled BETWEEN 0 AND dispatched),
 claimed_at timestamptz,
 finished_at timestamptz,
 end_reason text CHECK(end_reason IN ('SESSION_BLOCKED','REQUEST_CONTRACT_BLOCKED','BALANCE_EXHAUSTED','DISPATCH_UNCERTAIN','RESPONSE_REJECTED','SETTLEMENT_UNCONFIRMED','LOOKUP_RESPONSE_HELD','EVIDENCE_SETTLEMENT_UNCONFIRMED','FINISHED_REVIEW_REQUIRED'))
);
INSERT INTO stage5o.session(id,state) VALUES(1,'DISARMED');
CREATE TABLE stage5o.attempts (
 step integer PRIMARY KEY CHECK(step BETWEEN 1 AND 4),
 planned integer NOT NULL CHECK((step<=3 AND planned=10) OR (step=4 AND planned BETWEEN 1 AND 6)),
 dispatched_at timestamptz NOT NULL,
 settled_at timestamptz,
 actual integer CHECK(actual>=0),
 accepted boolean,
 reason text CHECK(reason IN ('ENVELOPE_ACCEPTED','RESPONSE_REJECTED')),
 CHECK(settled_at IS NOT NULL OR (actual IS NULL AND accepted IS NULL AND reason IS NULL)),
 CHECK(accepted IS DISTINCT FROM true OR (actual=planned AND reason='ENVELOPE_ACCEPTED'))
);
CREATE TABLE stage5o.evidence (
 id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 family text NOT NULL CHECK(family IN ('cleaning_brush','drawer_organiser','storage_basket')),
 result_code text NOT NULL CHECK(result_code IN ('MISSING_PRODUCT','IDENTITY_OR_SAFETY_HOLD','DEMAND_PROXY_HOLD','PRICE_OR_COMPETITION_HOLD','HISTORY_OR_REFERENCE_HOLD','PRELIMINARY_DEMAND_REVIEW')),
 asin text UNIQUE CHECK(asin ~ '^[A-Z0-9]{10}$'),
 months integer, signal_months integer, price_pence integer, offer_count integer, cost_ceiling_pence integer,
 collected_at timestamptz NOT NULL,
 expires_at timestamptz NOT NULL CHECK(expires_at>collected_at),
 CHECK((result_code='PRELIMINARY_DEMAND_REVIEW' AND asin IS NOT NULL AND months IS NOT NULL AND months=12
 AND signal_months IS NOT NULL AND signal_months BETWEEN 10 AND 12 AND price_pence IS NOT NULL AND price_pence BETWEEN 500 AND 3000
 AND offer_count IS NOT NULL AND offer_count BETWEEN 1 AND 1000 AND cost_ceiling_pence IS NOT NULL AND cost_ceiling_pence=price_pence*40/100-100)
 OR (result_code<>'PRELIMINARY_DEMAND_REVIEW' AND asin IS NULL AND months IS NULL AND signal_months IS NULL AND price_pence IS NULL AND offer_count IS NULL AND cost_ceiling_pence IS NULL))
);
REVOKE ALL ON ALL TABLES IN SCHEMA stage5o FROM PUBLIC,monitor_ingestion,monitor_reader;
CREATE FUNCTION stage5o.ready() RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT 1 FROM stage5o.session s CROSS JOIN stage5d.control d CROSS JOIN stage5e.policy p
 CROSS JOIN stage5g.root_recovery g CROSS JOIN stage5i.batch_verification i CROSS JOIN stage5k.session k CROSS JOIN stage5l.session l CROSS JOIN stage5n.session n
 WHERE s.id=1 AND d.id=1 AND p.id=1 AND g.id=1 AND i.id=1 AND k.id=1 AND l.id=1
 AND d.state='BLOCKED' AND d.reserved=2 AND d.claimed_at IS NOT NULL AND d.finished_at IS NOT NULL
 AND d.first_actual IS NULL AND d.second_actual IS NULL
 AND g.state='BLOCKED' AND g.reason='INVALID_ROOT_RESPONSE' AND g.actual=1 AND g.reserved=1
 AND g.claimed_at<=g.dispatched_at AND g.dispatched_at<=g.finished_at
 AND i.state='BLOCKED' AND i.reason='MISSING_REQUESTED_CATEGORY' AND i.actual=1 AND i.reserved=1
 AND i.claimed_at<=i.dispatched_at AND i.dispatched_at<=i.finished_at
 AND k.state='BLOCKED' AND k.end_reason='EVIDENCE_SETTLEMENT_UNCONFIRMED'
 AND k.approved AND k.reserved=6 AND k.dispatched=6 AND k.settled=6
 AND k.claimed_at<=k.finished_at
 AND (SELECT count(*) FROM stage5k.attempts)=6
 AND NOT EXISTS(SELECT 1 FROM stage5k.attempts a WHERE a.actual IS DISTINCT FROM 1
 OR a.accepted IS DISTINCT FROM true OR a.reason IS DISTINCT FROM 'ENVELOPE_ACCEPTED'
 OR a.settled_at IS NULL OR a.dispatched_at>a.settled_at
 OR a.dispatched_at<k.claimed_at OR a.settled_at>k.finished_at)
 AND l.state='COMPLETE' AND l.end_reason='FINISHED_REVIEW_REQUIRED'
 AND l.reserved=6 AND l.dispatched=6 AND l.settled=6
 AND l.claimed_at<=l.finished_at AND l.finished_at<=l.expires_at
 AND l.evidence_until<=clock_timestamp() AND l.last_purge_at>=l.evidence_until
 AND (SELECT count(*) FROM stage5l.attempts)=6
 AND NOT EXISTS(SELECT 1 FROM stage5l.attempts a WHERE a.actual IS DISTINCT FROM 1
 OR a.accepted IS DISTINCT FROM true OR a.reason IS DISTINCT FROM 'ENVELOPE_ACCEPTED'
 OR a.settled_at IS NULL OR a.dispatched_at>a.settled_at
 OR a.dispatched_at<l.claimed_at OR a.settled_at>l.finished_at)
 AND NOT EXISTS(SELECT 1 FROM stage5l.evidence)
 AND NOT EXISTS(SELECT 1 FROM stage5e.evidence)
 AND NOT EXISTS(SELECT 1 FROM stage5k.evidence)
 AND n.id=1 AND n.state='COMPLETE' AND n.end_reason='FINISHED_REVIEW_REQUIRED'
 AND n.reserved=4 AND n.dispatched=4 AND n.settled=4 AND n.claimed_at<=n.finished_at AND n.finished_at<=n.expires_at
 AND n.evidence_until<=clock_timestamp() AND n.last_purge_at>=n.evidence_until
 AND (SELECT count(*) FROM stage5n.attempts)=4
 AND NOT EXISTS(SELECT 1 FROM stage5n.attempts a WHERE a.actual IS DISTINCT FROM 1 OR a.accepted IS DISTINCT FROM true
 OR a.reason IS DISTINCT FROM 'ENVELOPE_ACCEPTED' OR a.settled_at IS NULL OR a.dispatched_at>a.settled_at
 OR a.dispatched_at<n.claimed_at OR a.settled_at>n.finished_at)
 AND NOT EXISTS(SELECT 1 FROM stage5n.evidence)
 AND n.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND n.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND NOT EXISTS(SELECT 1 FROM stage5o.evidence)
 -- Each successful purge must cover the entire activation window plus a margin.
 AND p.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND k.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND l.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND s.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND k.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND p.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND l.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND s.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND s.approved AND s.prior_reviewed AND s.cost_reviewed AND s.balance_attested>=36
 AND length(trim(s.terms_reference)) BETWEEN 1 AND 300
 AND s.expires_at>clock_timestamp() AND s.expires_at<=clock_timestamp()+interval '15 minutes'
 AND s.evidence_until>=s.expires_at+interval '60 seconds'
 AND s.evidence_until<=s.renewal_at-interval '1 day'
 AND s.evidence_until<=clock_timestamp()+interval '2 hours');
$$;
CREATE FUNCTION stage5o.claim() RETURNS timestamptz
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE deadline timestamptz;
BEGIN
 UPDATE stage5o.session SET state='CLAIMED',reserved=36,claimed_at=clock_timestamp()
 WHERE id=1 AND state='ARMED' AND reserved=0 AND dispatched=0 AND settled=0
 AND claimed_at IS NULL AND finished_at IS NULL AND end_reason IS NULL AND NOT EXISTS(SELECT 1 FROM stage5o.attempts)
 AND expires_at>clock_timestamp()+interval '7 minutes' AND stage5o.ready()
 RETURNING expires_at-interval '60 seconds' INTO deadline;
 RETURN deadline;
END $$;
CREATE FUNCTION stage5o.authorize_send(request_step integer,planned_cost integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF request_step IS NULL OR request_step NOT BETWEEN 1 AND 4 OR planned_cost IS NULL OR NOT ((request_step<=3 AND planned_cost=10) OR (request_step=4 AND planned_cost BETWEEN 1 AND 6)) THEN RETURN false; END IF;
 UPDATE stage5o.session SET dispatched=request_step
 WHERE id=1 AND state='CLAIMED' AND reserved=36 AND dispatched=settled AND request_step=settled+1
 AND expires_at>clock_timestamp()+interval '90 seconds' AND stage5o.ready();
 IF NOT FOUND THEN RETURN false; END IF;
 INSERT INTO stage5o.attempts(step,planned,dispatched_at) VALUES(request_step,planned_cost,clock_timestamp());
 RETURN true;
END $$;
CREATE FUNCTION stage5o.settle(request_step integer,reported_actual integer,is_accepted boolean,outcome text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF request_step IS NULL OR request_step NOT BETWEEN 1 AND 4 OR is_accepted IS NULL
 OR (reported_actual IS NOT NULL AND reported_actual<0)
 OR outcome IS NULL OR outcome NOT IN ('ENVELOPE_ACCEPTED','RESPONSE_REJECTED')
 OR (is_accepted AND (reported_actual IS NULL OR outcome<>'ENVELOPE_ACCEPTED'
 OR NOT EXISTS(SELECT 1 FROM stage5o.attempts WHERE step=request_step AND planned=reported_actual)))
 OR (NOT is_accepted AND outcome<>'RESPONSE_REJECTED') THEN RETURN false; END IF;
 UPDATE stage5o.session SET settled=request_step,
   state=CASE WHEN is_accepted THEN 'CLAIMED' ELSE 'BLOCKED' END,
   finished_at=CASE WHEN is_accepted THEN NULL ELSE clock_timestamp() END,
   end_reason=CASE WHEN is_accepted THEN NULL ELSE 'RESPONSE_REJECTED' END
 WHERE id=1 AND state='CLAIMED' AND reserved=36 AND dispatched=request_step AND settled=request_step-1;
 IF NOT FOUND THEN RETURN false; END IF;
 UPDATE stage5o.attempts SET settled_at=clock_timestamp(),actual=reported_actual,accepted=is_accepted,reason=outcome
 WHERE step=request_step AND settled_at IS NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'SETTLEMENT_INCONSISTENT'; END IF;
 RETURN true;
END $$;
CREATE FUNCTION stage5o.block(outcome text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF outcome IS NULL OR outcome NOT IN ('SESSION_BLOCKED','REQUEST_CONTRACT_BLOCKED','BALANCE_EXHAUSTED','DISPATCH_UNCERTAIN','RESPONSE_REJECTED','SETTLEMENT_UNCONFIRMED','LOOKUP_RESPONSE_HELD','EVIDENCE_SETTLEMENT_UNCONFIRMED') THEN RETURN false; END IF;
 UPDATE stage5o.session SET state='BLOCKED',finished_at=clock_timestamp(),end_reason=outcome
 WHERE id=1 AND state='CLAIMED' AND finished_at IS NULL;
 RETURN FOUND;
END $$;
CREATE FUNCTION stage5o.finish(results jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE s stage5o.session%ROWTYPE; entry jsonb; stamp timestamptz; deadline timestamptz; k text;
 keys text[]:=ARRAY['family','result_code','asin','months','signal_months','price_pence','offer_count','cost_ceiling_pence'];
BEGIN
 SELECT * INTO s FROM stage5o.session WHERE id=1 FOR UPDATE;
 IF s.state<>'CLAIMED' OR s.reserved<>36 OR s.dispatched<>s.settled OR s.settled NOT IN (3,4)
 OR (SELECT count(*) FROM stage5o.attempts WHERE accepted AND actual=planned AND settled_at IS NOT NULL)<>s.settled
 OR NOT stage5o.ready() OR results IS NULL OR jsonb_typeof(results)<>'array'
 OR octet_length(results::text)>4000 THEN RETURN false; END IF;
 IF jsonb_array_length(results)<>COALESCE((SELECT planned FROM stage5o.attempts WHERE step=4),0) THEN RETURN false; END IF;
 FOR entry IN SELECT value FROM jsonb_array_elements(results) LOOP
   IF jsonb_typeof(entry)<>'object' OR NOT (entry ?& keys) OR (entry-keys)<>'{}'::jsonb
      OR jsonb_typeof(entry->'family')<>'string' OR jsonb_typeof(entry->'result_code')<>'string'
      OR jsonb_typeof(entry->'asin') NOT IN ('string','null')
      OR (entry->>'asin' IS NOT NULL AND entry->>'asin' !~ '^[A-Z0-9]{10}$') THEN RETURN false; END IF;
   FOREACH k IN ARRAY keys[4:8] LOOP
     IF jsonb_typeof(entry->k) NOT IN ('number','null') OR (entry->>k IS NOT NULL AND entry->>k !~ '^[0-9]{1,5}$') THEN RETURN false; END IF;
   END LOOP;
 END LOOP;
 IF EXISTS(SELECT 1 FROM jsonb_array_elements(results) e GROUP BY e->>'family' HAVING count(*)>2) THEN RETURN false; END IF;
 stamp:=clock_timestamp();
 deadline:=least(s.evidence_until,stamp+interval '2 hours');
 INSERT INTO stage5o.evidence(family,result_code,asin,months,signal_months,price_pence,offer_count,cost_ceiling_pence,collected_at,expires_at)
 SELECT x.family,x.result_code,x.asin,x.months,x.signal_months,x.price_pence,x.offer_count,x.cost_ceiling_pence,stamp,deadline
 FROM jsonb_to_recordset(results) AS x(family text,result_code text,asin text,months integer,signal_months integer,price_pence integer,offer_count integer,cost_ceiling_pence integer);
 UPDATE stage5o.session SET state='COMPLETE',finished_at=stamp,end_reason='FINISHED_REVIEW_REQUIRED' WHERE id=1;
 RETURN true;
END $$;
CREATE FUNCTION stage5o.purge_expired() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE n integer; locked integer;
BEGIN
 SELECT id INTO locked FROM stage5o.session WHERE id=1 FOR UPDATE;
 DELETE FROM stage5o.evidence e WHERE e.expires_at<=clock_timestamp()
 OR NOT EXISTS(SELECT 1 FROM stage5o.session s WHERE id=1 AND s.approved AND s.state='COMPLETE'
 AND s.evidence_until>clock_timestamp() AND s.renewal_at-interval '1 day'>clock_timestamp());
 GET DIAGNOSTICS n=ROW_COUNT;
 UPDATE stage5o.session SET last_purge_at=clock_timestamp() WHERE id=1;
 RETURN n;
END $$;
CREATE FUNCTION stage5o.read_private_evidence() RETURNS SETOF stage5o.evidence
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT e.* FROM stage5o.evidence e CROSS JOIN stage5o.session s WHERE s.id=1 AND s.state='COMPLETE'
 AND s.approved AND e.expires_at>clock_timestamp() AND s.evidence_until>clock_timestamp()
 AND s.renewal_at-interval '1 day'>clock_timestamp();
$$;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA stage5o FROM PUBLIC,monitor_ingestion,monitor_reader;
GRANT USAGE ON SCHEMA stage5o TO monitor_ingestion;
GRANT EXECUTE ON FUNCTION stage5o.claim(),stage5o.authorize_send(integer,integer),stage5o.settle(integer,integer,boolean,text),stage5o.block(text),stage5o.finish(jsonb),stage5o.purge_expired() TO monitor_ingestion;
COMMIT;
