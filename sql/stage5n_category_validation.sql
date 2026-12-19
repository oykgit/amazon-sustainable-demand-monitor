-- Stage 5N disarmed-only migration. Preserve every prior ledger, including Stage 5L.
BEGIN;
CREATE SCHEMA stage5n;
REVOKE ALL ON SCHEMA stage5n FROM PUBLIC;
CREATE TABLE stage5n.session (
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
 balance_attested integer CHECK(balance_attested>=4),
 reserved integer NOT NULL DEFAULT 0 CHECK(reserved IN (0,4)),
 dispatched integer NOT NULL DEFAULT 0 CHECK(dispatched BETWEEN 0 AND 4),
 settled integer NOT NULL DEFAULT 0 CHECK(settled BETWEEN 0 AND dispatched),
 claimed_at timestamptz,
 finished_at timestamptz,
 end_reason text CHECK(end_reason IN ('SESSION_BLOCKED','REQUEST_CONTRACT_BLOCKED','BALANCE_EXHAUSTED','DISPATCH_UNCERTAIN','RESPONSE_REJECTED','SETTLEMENT_UNCONFIRMED','LOOKUP_RESPONSE_HELD','EVIDENCE_SETTLEMENT_UNCONFIRMED','FINISHED_REVIEW_REQUIRED'))
);
INSERT INTO stage5n.session(id,state) VALUES(1,'DISARMED');
CREATE TABLE stage5n.attempts (
 step integer PRIMARY KEY CHECK(step BETWEEN 1 AND 4),
 dispatched_at timestamptz NOT NULL,
 settled_at timestamptz,
 actual integer CHECK(actual BETWEEN 0 AND 1),
 accepted boolean,
 reason text CHECK(reason IN ('BALANCE_UNKNOWN_OR_NEGATIVE','CONNECTION_RESET','CONNECT_TIMEOUT','DECOMPRESSED_BODY_LIMIT','DISPATCH_BLOCKED','DNS_FAILURE','DUPLICATE_JSON_KEY','ENVELOPE_ACCEPTED','GZIP_DECODE_FAILURE','HTTP_ACCESS_NOT_GRANTED','HTTP_BAD_REQUEST','HTTP_FORBIDDEN','HTTP_GATEWAY_ERROR','HTTP_GATEWAY_TIMEOUT','HTTP_OTHER_NON_SUCCESS','HTTP_PARAMETER_OR_METHOD_REJECTED','HTTP_PROVIDER_ERROR','HTTP_TIMEOUT','HTTP_TOKENS_OR_RATE_LIMIT','HTTP_UNAUTHORIZED','HTTP_UNAVAILABLE','INSUFFICIENT_SECOND_REQUEST_BALANCE','INVALID_BROWSE_FLAG','INVALID_CATEGORY_IDENTITY','INVALID_CATEGORY_MAP','INVALID_CHILDREN','INVALID_HTTP_STATUS','INVALID_JSON','INVALID_NAME','INVALID_PARENT','INVALID_RESPONSE','INVALID_RESPONSE_SIZE','INVALID_ROOT_RESPONSE','INVALID_SYNTHETIC_INPUT','INVALID_TEXT_ENCODING','NONFINITE_JSON','READ_TIMEOUT','TLS_FAILURE','TOKEN_ACCOUNTING_UNEXPECTED','TRANSPORT_UNCERTAIN','UNEXPECTED_CATEGORY','UNKNOWN_VALIDATION_FAILURE','UNSUPPORTED_ENCODING','WIRE_LIMIT_OR_INVALID_TYPE','WRONG_MARKET')),
 CHECK(settled_at IS NOT NULL OR (actual IS NULL AND accepted IS NULL AND reason IS NULL)),
 CHECK(accepted IS DISTINCT FROM true OR actual IS NOT NULL)
);
CREATE TABLE stage5n.evidence (
 family text PRIMARY KEY CHECK(family IN ('cleaning_brush','drawer_organiser','storage_basket')),
 result_code text NOT NULL CHECK(result_code IN ('STRUCTURAL_MATCH_REVIEW_ONLY','NO_ELIGIBLE_SEARCH_MATCH','SEARCH_SATURATED_REVIEW','SEARCH_RESULT_LIMIT_EXCEEDED','TOO_MANY_MATCHES_REVIEW','BATCH_CAPACITY_REVIEW','CROSS_FAMILY_ID_CONFLICT','MULTIPLE_CANDIDATES_REVIEW','LOOKUP_CATEGORY_MISSING','SEARCH_LOOKUP_IDENTITY_CHANGED','LOOKUP_NOT_LEAF_BROWSE','MISSING_ANCESTOR','PARENT_LABEL_MISMATCH','INVALID_PARENT_CHAIN','ANCESTOR_POLICY_REJECTED','ROOT_LABEL_MISMATCH','PARENT_CHILD_LINK_MISMATCH')),
 category_id bigint UNIQUE CHECK(category_id BETWEEN 1 AND 9223372036854775806 AND category_id<>560800),
 parent_id bigint CHECK(parent_id BETWEEN 1 AND 9223372036854775806 AND parent_id<>560800),
 collected_at timestamptz NOT NULL,
 expires_at timestamptz NOT NULL CHECK(expires_at>collected_at),
 CHECK((result_code='STRUCTURAL_MATCH_REVIEW_ONLY' AND category_id IS NOT NULL AND parent_id IS NOT NULL AND category_id<>parent_id)
 OR (result_code<>'STRUCTURAL_MATCH_REVIEW_ONLY' AND category_id IS NULL AND parent_id IS NULL))
);
REVOKE ALL ON ALL TABLES IN SCHEMA stage5n FROM PUBLIC,monitor_ingestion,monitor_reader;
CREATE FUNCTION stage5n.ready() RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT 1 FROM stage5n.session s CROSS JOIN stage5d.control d CROSS JOIN stage5e.policy p
 CROSS JOIN stage5g.root_recovery g CROSS JOIN stage5i.batch_verification i CROSS JOIN stage5k.session k CROSS JOIN stage5l.session l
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
 AND NOT EXISTS(SELECT 1 FROM stage5n.evidence)
 -- Each successful purge must cover the entire activation window plus a margin.
 AND p.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND k.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND l.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND s.last_purge_at+interval '30 minutes'>=s.expires_at+interval '1 minute'
 AND k.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND p.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND l.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND s.last_purge_at BETWEEN clock_timestamp()-interval '30 minutes' AND clock_timestamp()
 AND s.approved AND s.prior_reviewed AND s.cost_reviewed AND s.balance_attested>=4
 AND length(trim(s.terms_reference)) BETWEEN 1 AND 300
 AND s.expires_at>clock_timestamp() AND s.expires_at<=clock_timestamp()+interval '15 minutes'
 AND s.evidence_until>=s.expires_at+interval '60 seconds'
 AND s.evidence_until<=s.renewal_at-interval '1 day'
 AND s.evidence_until<=clock_timestamp()+interval '2 hours');
$$;
CREATE FUNCTION stage5n.claim() RETURNS timestamptz
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE deadline timestamptz;
BEGIN
 UPDATE stage5n.session SET state='CLAIMED',reserved=4,claimed_at=clock_timestamp()
 WHERE id=1 AND state='ARMED' AND reserved=0 AND dispatched=0 AND settled=0
 AND claimed_at IS NULL AND finished_at IS NULL AND end_reason IS NULL AND NOT EXISTS(SELECT 1 FROM stage5n.attempts)
 AND expires_at>clock_timestamp()+interval '5 minutes' AND stage5n.ready()
 RETURNING expires_at-interval '60 seconds' INTO deadline;
 RETURN deadline;
END $$;
CREATE FUNCTION stage5n.authorize_send(request_step integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF request_step IS NULL OR request_step NOT BETWEEN 1 AND 4 THEN RETURN false; END IF;
 UPDATE stage5n.session SET dispatched=request_step
 WHERE id=1 AND state='CLAIMED' AND reserved=4 AND dispatched=settled AND request_step=settled+1
 AND expires_at>clock_timestamp()+interval '90 seconds' AND stage5n.ready();
 IF NOT FOUND THEN RETURN false; END IF;
 INSERT INTO stage5n.attempts(step,dispatched_at) VALUES(request_step,clock_timestamp());
 RETURN true;
END $$;
CREATE FUNCTION stage5n.settle(request_step integer,reported_actual integer,is_accepted boolean,outcome text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF request_step IS NULL OR request_step NOT BETWEEN 1 AND 4 OR is_accepted IS NULL
 OR (reported_actual IS NOT NULL AND reported_actual NOT BETWEEN 0 AND 1)
 OR outcome IS NULL OR outcome NOT IN ('BALANCE_UNKNOWN_OR_NEGATIVE','CONNECTION_RESET','CONNECT_TIMEOUT','DECOMPRESSED_BODY_LIMIT','DISPATCH_BLOCKED','DNS_FAILURE','DUPLICATE_JSON_KEY','ENVELOPE_ACCEPTED','GZIP_DECODE_FAILURE','HTTP_ACCESS_NOT_GRANTED','HTTP_BAD_REQUEST','HTTP_FORBIDDEN','HTTP_GATEWAY_ERROR','HTTP_GATEWAY_TIMEOUT','HTTP_OTHER_NON_SUCCESS','HTTP_PARAMETER_OR_METHOD_REJECTED','HTTP_PROVIDER_ERROR','HTTP_TIMEOUT','HTTP_TOKENS_OR_RATE_LIMIT','HTTP_UNAUTHORIZED','HTTP_UNAVAILABLE','INSUFFICIENT_SECOND_REQUEST_BALANCE','INVALID_BROWSE_FLAG','INVALID_CATEGORY_IDENTITY','INVALID_CATEGORY_MAP','INVALID_CHILDREN','INVALID_HTTP_STATUS','INVALID_JSON','INVALID_NAME','INVALID_PARENT','INVALID_RESPONSE','INVALID_RESPONSE_SIZE','INVALID_ROOT_RESPONSE','INVALID_SYNTHETIC_INPUT','INVALID_TEXT_ENCODING','NONFINITE_JSON','READ_TIMEOUT','TLS_FAILURE','TOKEN_ACCOUNTING_UNEXPECTED','TRANSPORT_UNCERTAIN','UNEXPECTED_CATEGORY','UNKNOWN_VALIDATION_FAILURE','UNSUPPORTED_ENCODING','WIRE_LIMIT_OR_INVALID_TYPE','WRONG_MARKET')
 OR (is_accepted AND (reported_actual IS NULL OR outcome<>'ENVELOPE_ACCEPTED'))
 OR (NOT is_accepted AND outcome='ENVELOPE_ACCEPTED') THEN RETURN false; END IF;
 UPDATE stage5n.session SET settled=request_step,
   state=CASE WHEN is_accepted THEN 'CLAIMED' ELSE 'BLOCKED' END,
   finished_at=CASE WHEN is_accepted THEN NULL ELSE clock_timestamp() END,
   end_reason=CASE WHEN is_accepted THEN NULL ELSE 'RESPONSE_REJECTED' END
 WHERE id=1 AND state='CLAIMED' AND reserved=4 AND dispatched=request_step AND settled=request_step-1;
 IF NOT FOUND THEN RETURN false; END IF;
 UPDATE stage5n.attempts SET settled_at=clock_timestamp(),actual=reported_actual,accepted=is_accepted,reason=outcome
 WHERE step=request_step AND settled_at IS NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'SETTLEMENT_INCONSISTENT'; END IF;
 RETURN true;
END $$;
CREATE FUNCTION stage5n.block(outcome text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF outcome IS NULL OR outcome NOT IN ('SESSION_BLOCKED','REQUEST_CONTRACT_BLOCKED','BALANCE_EXHAUSTED','DISPATCH_UNCERTAIN','RESPONSE_REJECTED','SETTLEMENT_UNCONFIRMED','LOOKUP_RESPONSE_HELD','EVIDENCE_SETTLEMENT_UNCONFIRMED') THEN RETURN false; END IF;
 UPDATE stage5n.session SET state='BLOCKED',finished_at=clock_timestamp(),end_reason=outcome
 WHERE id=1 AND state='CLAIMED' AND finished_at IS NULL;
 RETURN FOUND;
END $$;
CREATE FUNCTION stage5n.finish(results jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE s stage5n.session%ROWTYPE; entry jsonb; stamp timestamptz; deadline timestamptz;
BEGIN
 SELECT * INTO s FROM stage5n.session WHERE id=1 FOR UPDATE;
 IF s.state<>'CLAIMED' OR s.reserved<>4 OR s.dispatched<>s.settled OR s.settled NOT IN (3,4)
 OR (SELECT count(*) FROM stage5n.attempts WHERE accepted AND reason='ENVELOPE_ACCEPTED'
 AND actual IS NOT NULL AND settled_at IS NOT NULL)<>s.settled
 OR NOT stage5n.ready() OR results IS NULL OR jsonb_typeof(results)<>'array'
 OR octet_length(results::text)>4000 THEN RETURN false; END IF;
 IF jsonb_array_length(results)<>3 THEN RETURN false; END IF;
 FOR entry IN SELECT value FROM jsonb_array_elements(results) LOOP
   IF jsonb_typeof(entry)<>'object' THEN RETURN false; END IF;
   IF NOT (entry ?& ARRAY['family','result_code','category_id','parent_id']) OR
      (entry - ARRAY['family','result_code','category_id','parent_id'])<>'{}'::jsonb
      OR jsonb_typeof(entry->'family')<>'string' OR jsonb_typeof(entry->'result_code')<>'string'
      OR jsonb_typeof(entry->'category_id') NOT IN ('number','null')
      OR jsonb_typeof(entry->'parent_id') NOT IN ('number','null')
      OR (s.settled=3 AND entry->>'category_id' IS NOT NULL)
      OR (entry->>'category_id' IS NOT NULL AND entry->>'category_id' !~ '^[1-9][0-9]{0,18}$')
      OR (entry->>'parent_id' IS NOT NULL AND entry->>'parent_id' !~ '^[1-9][0-9]{0,18}$')
   THEN RETURN false; END IF;
 END LOOP;
 stamp:=clock_timestamp();
 deadline:=least(s.evidence_until,stamp+interval '2 hours');
 INSERT INTO stage5n.evidence(family,result_code,category_id,parent_id,collected_at,expires_at)
 SELECT x.family,x.result_code,x.category_id,x.parent_id,stamp,deadline
 FROM jsonb_to_recordset(results) AS x(family text,result_code text,category_id bigint,parent_id bigint);
 UPDATE stage5n.session SET state='COMPLETE',finished_at=stamp,end_reason='FINISHED_REVIEW_REQUIRED' WHERE id=1;
 RETURN true;
END $$;
CREATE FUNCTION stage5n.purge_expired() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE n integer; locked integer;
BEGIN
 SELECT id INTO locked FROM stage5n.session WHERE id=1 FOR UPDATE;
 DELETE FROM stage5n.evidence e WHERE e.expires_at<=clock_timestamp()
 OR NOT EXISTS(SELECT 1 FROM stage5n.session s WHERE id=1 AND s.approved AND s.state='COMPLETE'
 AND s.evidence_until>clock_timestamp() AND s.renewal_at-interval '1 day'>clock_timestamp());
 GET DIAGNOSTICS n=ROW_COUNT;
 UPDATE stage5n.session SET last_purge_at=clock_timestamp() WHERE id=1;
 RETURN n;
END $$;
CREATE FUNCTION stage5n.read_private_evidence() RETURNS TABLE(family text,result_code text,category_id bigint,parent_id bigint,collected_at timestamptz,expires_at timestamptz)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT e.family,e.result_code,e.category_id,e.parent_id,e.collected_at,e.expires_at
 FROM stage5n.evidence e CROSS JOIN stage5n.session s WHERE s.id=1 AND s.state='COMPLETE'
 AND s.approved AND e.expires_at>clock_timestamp() AND s.evidence_until>clock_timestamp()
 AND s.renewal_at-interval '1 day'>clock_timestamp();
$$;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA stage5n FROM PUBLIC,monitor_ingestion,monitor_reader;
GRANT USAGE ON SCHEMA stage5n TO monitor_ingestion;
GRANT EXECUTE ON FUNCTION stage5n.claim(),stage5n.authorize_send(integer),stage5n.settle(integer,integer,boolean,text),stage5n.block(text),stage5n.finish(jsonb),stage5n.purge_expired() TO monitor_ingestion;
COMMIT;
