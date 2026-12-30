-- Additive, disarmed by default. Install only after source terms and roles review.
BEGIN;
CREATE SCHEMA expanded_commercial_source;
REVOKE ALL ON SCHEMA expanded_commercial_source FROM PUBLIC;
GRANT USAGE ON SCHEMA expanded_commercial_source TO monitor_ingestion,monitor_reader;
CREATE TABLE expanded_commercial_source.control(
 id integer PRIMARY KEY CHECK(id=1),
 approved boolean NOT NULL DEFAULT false,
 terms_reference text,
 authorized_until timestamptz,
 last_purge_at timestamptz,
 state text NOT NULL DEFAULT 'DISARMED' CHECK(state IN ('DISARMED','ARMED','CLAIMED','COMPLETE','BLOCKED')),
 candidate_id integer,
 deadline timestamptz,
 dispatched integer NOT NULL DEFAULT 0 CHECK(dispatched BETWEEN 0 AND 7),
 settled integer NOT NULL DEFAULT 0 CHECK(settled BETWEEN 0 AND 7 AND settled<=dispatched),
 result jsonb,
 expires_at timestamptz,
 CHECK(result IS NULL OR (state='COMPLETE' AND expires_at IS NOT NULL AND octet_length(result::text)<=2000))
);
INSERT INTO expanded_commercial_source.control(id) VALUES(1);
REVOKE ALL ON ALL TABLES IN SCHEMA expanded_commercial_source FROM PUBLIC,monitor_ingestion,monitor_reader;

CREATE FUNCTION expanded_commercial_source.candidate() RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('asin',e.asin,'observed_price_gbp',(e.price_pence::numeric/100)::text,
 'expires_at',e.expires_at,'status','SOURCE_AND_COMMERCIAL_EVIDENCE_REQUIRED')
 FROM expanded_uk.private_evidence() e CROSS JOIN expanded_commercial_source.control c
 WHERE c.id=1 AND c.state='ARMED' AND c.approved
 AND length(trim(c.terms_reference))>0 AND c.authorized_until>clock_timestamp()
 AND c.last_purge_at>clock_timestamp()-interval '30 minutes'
 AND e.result_code='PRELIMINARY_DEMAND_REVIEW'
 ORDER BY e.signal_months DESC,e.cost_ceiling_pence DESC,e.offer_count,e.asin LIMIT 1
$$;
CREATE FUNCTION expanded_commercial_source.claim(target text,until_at timestamptz,cap integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c expanded_commercial_source.control%ROWTYPE; evidence_id integer;
BEGIN
 SELECT * INTO c FROM expanded_commercial_source.control WHERE id=1 FOR UPDATE;
 IF NOT FOUND OR c.state<>'ARMED' OR NOT c.approved OR c.terms_reference IS NULL OR length(trim(c.terms_reference))=0
 OR c.authorized_until IS NULL OR c.last_purge_at IS NULL OR c.last_purge_at<=clock_timestamp()-interval '30 minutes' OR cap<>7 OR until_at IS NULL
 OR until_at<=clock_timestamp() OR until_at>c.authorized_until OR until_at>clock_timestamp()+interval '10 minutes'
 OR c.dispatched<>0 OR c.settled<>0 THEN RETURN false; END IF;
 SELECT e.id INTO evidence_id FROM expanded_uk.private_evidence() e
 WHERE e.asin=target AND e.result_code='PRELIMINARY_DEMAND_REVIEW' AND e.expires_at>=until_at
 ORDER BY e.expires_at DESC LIMIT 1;
 IF NOT FOUND THEN RETURN false; END IF;
 UPDATE expanded_commercial_source.control SET state='CLAIMED',candidate_id=evidence_id,deadline=until_at WHERE id=1;
 RETURN true;
END $$;
CREATE FUNCTION expanded_commercial_source.permit(operation text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c expanded_commercial_source.control%ROWTYPE;
 ops text[]:=ARRAY['amazon_oauth','catalog','offers','restrictions','fees','ebay_oauth','ebay_search'];
BEGIN
 SELECT * INTO c FROM expanded_commercial_source.control WHERE id=1 FOR UPDATE;
 IF NOT FOUND OR c.state<>'CLAIMED' OR NOT c.approved OR c.deadline<=clock_timestamp()
 OR c.authorized_until<=clock_timestamp() OR c.last_purge_at IS NULL OR c.last_purge_at<=clock_timestamp()-interval '30 minutes' OR c.dispatched<>c.settled OR c.dispatched>=7
 OR operation IS DISTINCT FROM ops[c.dispatched+1]
 OR NOT EXISTS(SELECT 1 FROM expanded_uk.private_evidence() e WHERE e.id=c.candidate_id AND e.result_code='PRELIMINARY_DEMAND_REVIEW')
 THEN RETURN false; END IF;
 UPDATE expanded_commercial_source.control SET dispatched=dispatched+1 WHERE id=1;
 RETURN true;
END $$;
CREATE FUNCTION expanded_commercial_source.settle(operation text,accepted boolean) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c expanded_commercial_source.control%ROWTYPE;
 ops text[]:=ARRAY['amazon_oauth','catalog','offers','restrictions','fees','ebay_oauth','ebay_search'];
BEGIN
 SELECT * INTO c FROM expanded_commercial_source.control WHERE id=1 FOR UPDATE;
 IF NOT FOUND OR c.state<>'CLAIMED' OR c.dispatched<>c.settled+1 OR accepted IS NULL
 OR operation IS DISTINCT FROM ops[c.dispatched] THEN RETURN false; END IF;
 UPDATE expanded_commercial_source.control SET settled=settled+1,
 state=CASE WHEN accepted THEN 'CLAIMED' ELSE 'BLOCKED' END,
 candidate_id=CASE WHEN accepted THEN candidate_id ELSE NULL END WHERE id=1;
 RETURN true;
END $$;
CREATE FUNCTION expanded_commercial_source.finish(summary jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c expanded_commercial_source.control%ROWTYPE; expiry timestamptz;
BEGIN
 SELECT * INTO c FROM expanded_commercial_source.control WHERE id=1 FOR UPDATE;
 IF NOT FOUND OR c.state<>'CLAIMED' OR NOT c.approved OR c.deadline<=clock_timestamp()
 OR c.authorized_until<=clock_timestamp() OR c.last_purge_at IS NULL OR c.last_purge_at<=clock_timestamp()-interval '30 minutes' OR c.dispatched<>c.settled OR c.dispatched NOT IN (5,7)
 OR summary IS NULL OR jsonb_typeof(summary)<>'object'
 OR (summary-ARRAY['offer_rows','seller_count','restrictions','fee_estimate_pence','retail_lead_count','retail_minimum_pence'])<>'{}'::jsonb
 OR NOT(summary ?& ARRAY['offer_rows','seller_count','restrictions','fee_estimate_pence','retail_lead_count','retail_minimum_pence'])
 OR EXISTS(SELECT 1 FROM jsonb_each(summary) x WHERE jsonb_typeof(x.value) NOT IN ('number','null')
 OR (x.value::text<>'null' AND x.value::text !~ '^[0-9]{1,9}$'))
 THEN RETURN false; END IF;
 IF (summary->>'offer_rows') IS NULL OR (summary->>'seller_count') IS NULL OR (summary->>'restrictions') IS NULL
 OR (summary->>'fee_estimate_pence') IS NULL
 OR (summary->>'offer_rows')::integer>20 OR (summary->>'seller_count')::integer>(summary->>'offer_rows')::integer
 OR (summary->>'retail_lead_count')::integer>10
 OR (c.dispatched=5 AND ((summary->>'retail_lead_count') IS NOT NULL OR (summary->>'retail_minimum_pence') IS NOT NULL))
 OR (c.dispatched=7 AND ((summary->>'retail_lead_count') IS NULL OR
     ((summary->>'retail_lead_count')::integer=0)<>((summary->>'retail_minimum_pence') IS NULL)))
 THEN RETURN false; END IF;
 SELECT least(e.expires_at,c.authorized_until,clock_timestamp()+interval '2 hours') INTO expiry
 FROM expanded_uk.private_evidence() e WHERE e.id=c.candidate_id AND e.result_code='PRELIMINARY_DEMAND_REVIEW';
 IF NOT FOUND OR expiry<=clock_timestamp() THEN RETURN false; END IF;
 UPDATE expanded_commercial_source.control SET state='COMPLETE',result=summary,expires_at=expiry WHERE id=1;
 RETURN true;
END $$;
CREATE FUNCTION expanded_commercial_source.block() RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 UPDATE expanded_commercial_source.control SET state='BLOCKED',candidate_id=NULL WHERE id=1 AND state='CLAIMED';
 RETURN FOUND;
END $$;
CREATE FUNCTION expanded_commercial_source.purge() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE n integer;
BEGIN
 UPDATE expanded_commercial_source.control c SET result=NULL,candidate_id=NULL,expires_at=NULL
 WHERE c.id=1 AND c.result IS NOT NULL AND
 (NOT c.approved OR c.authorized_until<=clock_timestamp() OR c.expires_at<=clock_timestamp()
 OR NOT EXISTS(SELECT 1 FROM expanded_uk.private_evidence() e WHERE e.id=c.candidate_id));
 GET DIAGNOSTICS n=ROW_COUNT;
 UPDATE expanded_commercial_source.control SET state='BLOCKED',candidate_id=NULL
 WHERE id=1 AND state='CLAIMED' AND deadline<=clock_timestamp();
 UPDATE expanded_commercial_source.control SET last_purge_at=clock_timestamp() WHERE id=1;
 RETURN n;
END $$;
CREATE FUNCTION expanded_commercial_source.preview() RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('state',c.state,'dispatched',c.dispatched,'settled',c.settled,
 'asin',(SELECT e.asin FROM expanded_uk.private_evidence() e WHERE e.id=c.candidate_id AND c.approved AND c.authorized_until>clock_timestamp() AND c.expires_at>clock_timestamp()),
 'source_summary', CASE WHEN c.approved AND c.authorized_until>clock_timestamp() AND c.expires_at>clock_timestamp()
 AND EXISTS(SELECT 1 FROM expanded_uk.private_evidence() e WHERE e.id=c.candidate_id)
 THEN c.result ELSE NULL END)
 FROM expanded_commercial_source.control c WHERE c.id=1
$$;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA expanded_commercial_source FROM PUBLIC,monitor_ingestion,monitor_reader;
GRANT EXECUTE ON FUNCTION expanded_commercial_source.candidate(),expanded_commercial_source.claim(text,timestamptz,integer),
 expanded_commercial_source.permit(text),expanded_commercial_source.settle(text,boolean),
 expanded_commercial_source.finish(jsonb),expanded_commercial_source.block(),expanded_commercial_source.purge()
 TO monitor_ingestion;
GRANT EXECUTE ON FUNCTION expanded_commercial_source.preview() TO monitor_reader;
COMMIT;
