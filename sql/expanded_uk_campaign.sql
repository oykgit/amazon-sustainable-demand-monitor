-- DRAFT: additive disarmed expanded UK campaign. Requires isolated PostgreSQL tests before installation.
BEGIN;
CREATE SCHEMA expanded_uk;
REVOKE ALL ON SCHEMA expanded_uk FROM PUBLIC;
CREATE TABLE expanded_uk.policy(
 id integer PRIMARY KEY CHECK(id=1), state text NOT NULL DEFAULT 'DISARMED' CHECK(state IN ('DISARMED','ARMED','PAUSED')),
 approved boolean NOT NULL DEFAULT false, cost_reviewed boolean NOT NULL DEFAULT false,
 prior_reviewed boolean NOT NULL DEFAULT false, terms_reference text, renewal_at timestamptz,
 starts_at timestamptz, ends_at timestamptz, balance_attested integer CHECK(balance_attested>=980),
 email_approved boolean NOT NULL DEFAULT false, last_purge_at timestamptz,
 CHECK(ends_at IS NULL OR (starts_at IS NOT NULL AND ends_at>starts_at AND ends_at<=starts_at+interval '168 hours'))
);
INSERT INTO expanded_uk.policy(id) VALUES(1);
CREATE TABLE expanded_uk.runs(
 day date PRIMARY KEY, state text NOT NULL CHECK(state IN ('CLAIMED','COMPLETE','BLOCKED')),
 campaign_day integer NOT NULL UNIQUE CHECK(campaign_day BETWEEN 1 AND 7), reserved integer NOT NULL DEFAULT 140 CHECK(reserved=140), dispatched integer NOT NULL DEFAULT 0 CHECK(dispatched BETWEEN 0 AND 19),
 settled integer NOT NULL DEFAULT 0 CHECK(settled BETWEEN 0 AND dispatched),
 claimed_at timestamptz NOT NULL, deadline timestamptz NOT NULL, finished_at timestamptz, evidence_until timestamptz
);
CREATE TABLE expanded_uk.attempts(
 day date NOT NULL REFERENCES expanded_uk.runs(day), step integer NOT NULL CHECK(step BETWEEN 1 AND 19),
 planned integer NOT NULL CHECK((step<=7 AND planned=10) OR (step BETWEEN 8 AND 19 AND planned BETWEEN 1 AND 6)),
 dispatched_at timestamptz NOT NULL, settled_at timestamptz, actual integer CHECK(actual>=0),
 accepted boolean, reason text CHECK(reason IN ('ENVELOPE_ACCEPTED','RESPONSE_REJECTED')),
 PRIMARY KEY(day,step), CHECK(settled_at IS NOT NULL OR (actual IS NULL AND accepted IS NULL AND reason IS NULL)),
 CHECK(accepted IS DISTINCT FROM true OR (actual IS NOT NULL AND actual=planned AND reason='ENVELOPE_ACCEPTED'))
);
CREATE TABLE expanded_uk.families(campaign_day integer NOT NULL CHECK(campaign_day BETWEEN 1 AND 7),
 search_step integer NOT NULL CHECK(search_step BETWEEN 1 AND 7), family text PRIMARY KEY, category_group text NOT NULL,
 UNIQUE(campaign_day,search_step));
INSERT INTO expanded_uk.families VALUES
(1,1,'cleaning_brush','Cleaning'),
(1,2,'document_folder','Office'),
(1,3,'storage_basket','Storage'),
(1,4,'packing_cube','Travel'),
(1,5,'plant_clip','Garden'),
(1,6,'mailing_envelope','Packaging'),
(1,7,'pet_supply_organiser','Pet accessories'),
(2,1,'cloth_pegs','Laundry'),
(2,2,'notebook','Stationery'),
(2,3,'felt_pad','Furniture'),
(2,4,'drawer_organiser','Storage'),
(2,5,'craft_storage','Craft'),
(2,6,'sanding_block','DIY'),
(2,7,'pet_waste_bag_dispenser','Pet accessories'),
(3,1,'desk_organiser','Office'),
(3,2,'cleaning_cloth','Cleaning'),
(3,3,'luggage_tag','Travel'),
(3,4,'plant_label','Garden'),
(3,5,'gift_bag','Packaging'),
(3,6,'wardrobe_divider','Home'),
(3,7,'pet_waste_bags','Pet accessories'),
(4,1,'measuring_ruler','DIY'),
(4,2,'binder_clip','Office'),
(4,3,'laundry_bag','Laundry'),
(4,4,'drawer_handle','Furniture'),
(4,5,'thread_organiser','Sewing'),
(4,6,'nonfood_storage_box','Storage'),
(4,7,'pet_hair_remover','Pet accessories'),
(5,1,'clothes_hanger','Home'),
(5,2,'pencil_case','Stationery'),
(5,3,'plant_support','Garden'),
(5,4,'shoe_travel_bag','Travel'),
(5,5,'gift_tag','Packaging'),
(5,6,'furniture_protector','Furniture'),
(5,7,'pet_litter_mat','Pet accessories'),
(6,1,'shelf_divider','Home'),
(6,2,'document_holder','Office'),
(6,3,'scrapbook_paper','Craft'),
(6,4,'dry_duster','Cleaning'),
(6,5,'shoe_organiser','Shoe'),
(6,6,'tool_organiser','DIY'),
(6,7,'pet_bedding_cover','Pet accessories'),
(7,1,'boot_organiser','Auto storage'),
(7,2,'index_divider','Stationery'),
(7,3,'picture_frame','Home'),
(7,4,'peg_bag','Laundry'),
(7,5,'sewing_storage','Sewing'),
(7,6,'cable_clip','Office'),
(7,7,'pet_grooming_brush','Pet accessories');
CREATE TABLE expanded_uk.evidence(
 id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY, day date NOT NULL REFERENCES expanded_uk.runs(day),
 family text NOT NULL CHECK(family IN ('cleaning_brush','document_folder','storage_basket','packing_cube','plant_clip','mailing_envelope','pet_supply_organiser','cloth_pegs','notebook','felt_pad','drawer_organiser','craft_storage','sanding_block','pet_waste_bag_dispenser','desk_organiser','cleaning_cloth','luggage_tag','plant_label','gift_bag','wardrobe_divider','pet_waste_bags','measuring_ruler','binder_clip','laundry_bag','drawer_handle','thread_organiser','nonfood_storage_box','pet_hair_remover','clothes_hanger','pencil_case','plant_support','shoe_travel_bag','gift_tag','furniture_protector','pet_litter_mat','shelf_divider','document_holder','scrapbook_paper','dry_duster','shoe_organiser','tool_organiser','pet_bedding_cover','boot_organiser','index_divider','picture_frame','peg_bag','sewing_storage','cable_clip','pet_grooming_brush')),
 result_code text NOT NULL CHECK(result_code IN ('MISSING_PRODUCT','IDENTITY_HOLD','ADULT_STATUS_HOLD','VARIANT_OR_REDIRECT_HOLD','RISK_HOLD','METADATA_HOLD','FAMILY_HOLD','CATEGORY_REVIEW_HOLD','MATERIAL_OR_USE_REVIEW_HOLD','DEMAND_PROXY_HOLD','PRICE_OR_COMPETITION_HOLD','HISTORY_OR_REFERENCE_HOLD','PRELIMINARY_DEMAND_REVIEW')),
 asin text CHECK(asin ~ '^[A-Z0-9]{10}$'), months integer, signal_months integer, price_pence integer, offer_count integer, cost_ceiling_pence integer,
 collected_at timestamptz NOT NULL, expires_at timestamptz NOT NULL CHECK(expires_at>collected_at),
 UNIQUE(day,asin),
 CHECK((result_code='PRELIMINARY_DEMAND_REVIEW' AND asin IS NOT NULL AND months IS NOT NULL AND months=12
 AND signal_months IS NOT NULL AND signal_months BETWEEN 10 AND 12 AND price_pence IS NOT NULL AND price_pence BETWEEN 500 AND 3000
 AND offer_count IS NOT NULL AND offer_count BETWEEN 1 AND 1000 AND cost_ceiling_pence IS NOT NULL AND cost_ceiling_pence=price_pence*40/100-100)
 OR (result_code<>'PRELIMINARY_DEMAND_REVIEW' AND asin IS NULL AND months IS NULL AND signal_months IS NULL AND price_pence IS NULL AND offer_count IS NULL AND cost_ceiling_pence IS NULL))
);
CREATE TABLE expanded_uk.outbox(
 day date PRIMARY KEY, state text NOT NULL CHECK(state IN ('CLAIMED','ACCEPTED','UNCONFIRMED')),
 claimed_at timestamptz NOT NULL, settled_at timestamptz
);
REVOKE ALL ON ALL TABLES IN SCHEMA expanded_uk FROM PUBLIC,monitor_ingestion,monitor_reader;
CREATE FUNCTION expanded_uk.ready(until_at timestamptz) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT 1 FROM expanded_uk.policy p CROSS JOIN stage5p.policy old
 WHERE p.id=1 AND old.id=1 AND p.state='ARMED' AND p.approved AND p.cost_reviewed AND p.prior_reviewed
 AND p.balance_attested>=980 AND length(trim(p.terms_reference)) BETWEEN 1 AND 300
 AND p.starts_at<=clock_timestamp() AND p.ends_at>=until_at
 AND p.starts_at=(date_trunc('day',p.starts_at AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')
 AND p.ends_at=p.starts_at+interval '168 hours'
 AND p.renewal_at-interval '1 day'>=p.ends_at
 AND until_at>clock_timestamp() AND until_at<=clock_timestamp()+interval '30 minutes'
 AND (old.state IN ('DISARMED','PAUSED') OR old.ends_at<=clock_timestamp())
 AND (SELECT count(*) FROM stage5p.runs WHERE state='COMPLETE')=7
 AND (SELECT count(*) FROM stage5p.attempts WHERE accepted AND actual=planned)=28
 AND (SELECT sum(actual) FROM stage5p.attempts)=252
 AND NOT EXISTS(SELECT 1 FROM stage5p.attempts WHERE accepted IS DISTINCT FROM true OR actual IS DISTINCT FROM planned)
 AND NOT EXISTS(SELECT 1 FROM stage5e.evidence) AND NOT EXISTS(SELECT 1 FROM stage5k.evidence)
 AND NOT EXISTS(SELECT 1 FROM stage5l.evidence) AND NOT EXISTS(SELECT 1 FROM stage5n.evidence)
 AND NOT EXISTS(SELECT 1 FROM stage5o.evidence) AND NOT EXISTS(SELECT 1 FROM stage5p.evidence)
 AND NOT EXISTS(SELECT 1 FROM expanded_uk.evidence e WHERE e.expires_at<=clock_timestamp())
 AND NOT EXISTS(SELECT 1 FROM (VALUES(p.last_purge_at),(old.last_purge_at),
 ((SELECT last_purge_at FROM stage5e.policy WHERE id=1)),((SELECT last_purge_at FROM stage5k.session WHERE id=1)),
 ((SELECT last_purge_at FROM stage5l.session WHERE id=1)),((SELECT last_purge_at FROM stage5n.session WHERE id=1)),
 ((SELECT last_purge_at FROM stage5o.session WHERE id=1))) AS checks(stamp)
 WHERE stamp IS NULL OR stamp>clock_timestamp() OR stamp+interval '60 minutes'<until_at+interval '1 minute'));
$$;
CREATE FUNCTION expanded_uk.claim() RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE stamp timestamptz; due timestamptz; today date; day_index integer; p expanded_uk.policy%ROWTYPE;
BEGIN
 SELECT * INTO p FROM expanded_uk.policy WHERE id=1 FOR UPDATE;
 stamp:=clock_timestamp(); today:=(stamp AT TIME ZONE 'UTC')::date;
 day_index:=today-(p.starts_at AT TIME ZONE 'UTC')::date+1;
 due:=least(stamp+interval '30 minutes',p.ends_at,((today+1)::timestamp AT TIME ZONE 'UTC'));
 IF due IS NULL OR day_index IS NULL OR day_index NOT BETWEEN 1 AND 7 OR due<stamp+interval '25 minutes' OR NOT expanded_uk.ready(due)
 OR EXISTS(SELECT 1 FROM expanded_uk.runs WHERE day=today OR state<>'COMPLETE')
 OR (SELECT count(*) FROM expanded_uk.runs)>=7 OR (SELECT COALESCE(sum(reserved),0) FROM expanded_uk.runs)>840 THEN RETURN NULL; END IF;
 INSERT INTO expanded_uk.runs(day,campaign_day,state,claimed_at,deadline) VALUES(today,day_index,'CLAIMED',stamp,due);
 RETURN jsonb_build_object('day',today,'campaign_day',day_index,'deadline',due-interval '60 seconds');
END $$;
CREATE FUNCTION expanded_uk.authorize_send(run_day date,request_step integer,planned_cost integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE r expanded_uk.runs%ROWTYPE;
BEGIN
 IF run_day IS NULL OR request_step IS NULL OR planned_cost IS NULL OR NOT ((request_step BETWEEN 1 AND 7 AND planned_cost=10) OR (request_step BETWEEN 8 AND 19 AND planned_cost BETWEEN 1 AND 6)) THEN RETURN false; END IF;
 PERFORM id FROM expanded_uk.policy WHERE id=1 FOR UPDATE;
 SELECT * INTO r FROM expanded_uk.runs WHERE day=run_day FOR UPDATE;
 IF NOT FOUND OR r.state<>'CLAIMED' OR r.dispatched<>r.settled OR request_step<>r.settled+1
 OR (SELECT COALESCE(sum(planned),0) FROM expanded_uk.attempts WHERE day=run_day)+planned_cost>140
 OR r.deadline<=clock_timestamp()+interval '90 seconds' OR NOT expanded_uk.ready(r.deadline) THEN RETURN false; END IF;
 UPDATE expanded_uk.runs SET dispatched=request_step WHERE day=run_day;
 INSERT INTO expanded_uk.attempts(day,step,planned,dispatched_at) VALUES(run_day,request_step,planned_cost,clock_timestamp());
 RETURN true;
END $$;
CREATE FUNCTION expanded_uk.settle(run_day date,request_step integer,reported_actual integer,is_accepted boolean,outcome text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF run_day IS NULL OR request_step IS NULL OR request_step NOT BETWEEN 1 AND 19 OR is_accepted IS NULL OR (reported_actual IS NOT NULL AND reported_actual<0)
 OR outcome IS NULL OR (is_accepted AND (reported_actual IS NULL OR outcome<>'ENVELOPE_ACCEPTED' OR NOT EXISTS(SELECT 1 FROM expanded_uk.attempts WHERE day=run_day AND step=request_step AND planned=reported_actual)))
 OR (NOT is_accepted AND outcome<>'RESPONSE_REJECTED') THEN RETURN false; END IF;
 PERFORM id FROM expanded_uk.policy WHERE id=1 FOR UPDATE;
 UPDATE expanded_uk.runs SET settled=request_step,state=CASE WHEN is_accepted THEN 'CLAIMED' ELSE 'BLOCKED' END,
 finished_at=CASE WHEN is_accepted THEN NULL ELSE clock_timestamp() END
 WHERE day=run_day AND state='CLAIMED' AND dispatched=request_step AND settled=request_step-1;
 IF NOT FOUND THEN RETURN false; END IF;
 UPDATE expanded_uk.attempts SET settled_at=clock_timestamp(),actual=reported_actual,accepted=is_accepted,reason=outcome WHERE day=run_day AND step=request_step AND settled_at IS NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'SETTLEMENT_INCONSISTENT'; END IF;
 RETURN true;
END $$;
CREATE FUNCTION expanded_uk.block(run_day date) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 PERFORM id FROM expanded_uk.policy WHERE id=1 FOR UPDATE;
 UPDATE expanded_uk.runs SET state='BLOCKED',finished_at=clock_timestamp() WHERE day=run_day AND state='CLAIMED';
 RETURN FOUND;
END $$;
CREATE FUNCTION expanded_uk.finish(run_day date,results jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE p expanded_uk.policy%ROWTYPE; r expanded_uk.runs%ROWTYPE; entry jsonb; stamp timestamptz; expiry timestamptz; k text;
 keys text[]:=ARRAY['family','result_code','asin','months','signal_months','price_pence','offer_count','cost_ceiling_pence'];
BEGIN
 SELECT * INTO p FROM expanded_uk.policy WHERE id=1 FOR UPDATE;
 SELECT * INTO r FROM expanded_uk.runs WHERE day=run_day FOR UPDATE;
 IF NOT FOUND OR r.state<>'CLAIMED' OR r.dispatched<>r.settled OR r.settled NOT BETWEEN 7 AND 19
 OR (SELECT count(*) FROM expanded_uk.attempts WHERE day=run_day AND accepted AND actual=planned AND settled_at IS NOT NULL)<>r.settled
 OR NOT expanded_uk.ready(r.deadline) OR results IS NULL OR jsonb_typeof(results)<>'array' OR octet_length(results::text)>48000 THEN RETURN false; END IF;
 IF jsonb_array_length(results)<>COALESCE((SELECT sum(planned) FROM expanded_uk.attempts WHERE day=run_day AND step>=8),0) THEN RETURN false; END IF;
 FOR entry IN SELECT value FROM jsonb_array_elements(results) LOOP
   IF jsonb_typeof(entry)<>'object' OR NOT(entry ?& keys) OR (entry-keys)<>'{}'::jsonb
   OR jsonb_typeof(entry->'family')<>'string' OR jsonb_typeof(entry->'result_code')<>'string'
   OR jsonb_typeof(entry->'asin') NOT IN ('string','null')
   OR (entry->>'asin' IS NOT NULL AND entry->>'asin' !~ '^[A-Z0-9]{10}$') THEN RETURN false; END IF;
   FOREACH k IN ARRAY keys[4:8] LOOP
     IF jsonb_typeof(entry->k) NOT IN ('number','null') OR (entry->>k IS NOT NULL AND entry->>k !~ '^[0-9]{1,5}$') THEN RETURN false; END IF;
   END LOOP;
 END LOOP;
 IF EXISTS(SELECT 1 FROM jsonb_array_elements(results) e GROUP BY e->>'family' HAVING count(*)>10) THEN RETURN false; END IF;
 IF EXISTS(SELECT 1 FROM jsonb_array_elements(results) e WHERE NOT EXISTS(SELECT 1 FROM expanded_uk.families f WHERE f.campaign_day=r.campaign_day AND f.family=e->>'family')) THEN RETURN false; END IF;
 stamp:=clock_timestamp();expiry:=least(stamp+interval '2 hours',p.ends_at,p.renewal_at-interval '1 day');
 IF expiry<=stamp THEN RETURN false; END IF;
 INSERT INTO expanded_uk.evidence(day,family,result_code,asin,months,signal_months,price_pence,offer_count,cost_ceiling_pence,collected_at,expires_at)
 SELECT run_day,x.family,x.result_code,x.asin,x.months,x.signal_months,x.price_pence,x.offer_count,x.cost_ceiling_pence,stamp,expiry
 FROM jsonb_to_recordset(results) AS x(family text,result_code text,asin text,months integer,signal_months integer,price_pence integer,offer_count integer,cost_ceiling_pence integer);
 UPDATE expanded_uk.runs SET state='COMPLETE',finished_at=stamp,evidence_until=expiry WHERE day=run_day;
 RETURN true;
END $$;
CREATE FUNCTION expanded_uk.purge() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE n integer;
BEGIN
 PERFORM id FROM expanded_uk.policy WHERE id=1 FOR UPDATE;
 DELETE FROM expanded_uk.evidence e WHERE e.expires_at<=clock_timestamp() OR NOT EXISTS(
 SELECT 1 FROM expanded_uk.policy p JOIN expanded_uk.runs r ON r.day=e.day WHERE p.id=1 AND p.approved AND p.state='ARMED'
 AND p.ends_at>clock_timestamp() AND p.renewal_at-interval '1 day'>clock_timestamp()
 AND r.state='COMPLETE' AND r.evidence_until>clock_timestamp());
 GET DIAGNOSTICS n=ROW_COUNT;
 UPDATE expanded_uk.policy SET last_purge_at=clock_timestamp() WHERE id=1;
 RETURN n;
END $$;
CREATE FUNCTION expanded_uk.private_evidence() RETURNS SETOF expanded_uk.evidence
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT e.* FROM expanded_uk.evidence e JOIN expanded_uk.runs r ON r.day=e.day CROSS JOIN expanded_uk.policy p
 WHERE p.id=1 AND p.approved AND p.state='ARMED' AND p.ends_at>clock_timestamp() AND p.renewal_at-interval '1 day'>clock_timestamp()
 AND r.state='COMPLETE' AND r.evidence_until>clock_timestamp() AND e.expires_at>clock_timestamp();
$$;
CREATE FUNCTION expanded_uk.dashboard() RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('policy_state',CASE WHEN p.state='ARMED' AND p.ends_at<=clock_timestamp() THEN 'EXPIRED' ELSE p.state END,
 'ends_at',p.ends_at,'runs',(SELECT count(*) FROM expanded_uk.runs),'known_tokens',(SELECT COALESCE(sum(actual),0) FROM expanded_uk.attempts),
 'verified_opportunities',0,
 'history',COALESCE((SELECT jsonb_agg(x ORDER BY x.day DESC) FROM (SELECT r.day,r.state,r.dispatched,r.settled,
 (SELECT COALESCE(sum(actual),0) FROM expanded_uk.attempts a WHERE a.day=r.day) AS known_tokens,
 (SELECT count(*) FROM expanded_uk.attempts a WHERE a.day=r.day AND (a.actual IS NULL OR a.accepted IS DISTINCT FROM true)) AS unresolved_or_rejected
 FROM expanded_uk.runs r ORDER BY day DESC LIMIT 7) x),'[]'::jsonb),
 'search_coverage',COALESCE((SELECT jsonb_agg(x ORDER BY x.day,x.search_step) FROM
 (SELECT r.day,f.family,f.category_group,f.search_step,COALESCE(a.accepted,false) AS search_accepted
 FROM expanded_uk.runs r JOIN expanded_uk.families f ON f.campaign_day=r.campaign_day
 LEFT JOIN expanded_uk.attempts a ON a.day=r.day AND a.step=f.search_step) x),'[]'::jsonb),
 'evidence',COALESCE((SELECT jsonb_agg(x ORDER BY x.family,x.id) FROM expanded_uk.private_evidence() x),'[]'::jsonb),
 'email',COALESCE((SELECT jsonb_agg(x ORDER BY x.day DESC) FROM (SELECT day,state FROM expanded_uk.outbox ORDER BY day DESC LIMIT 7) x),'[]'::jsonb))
 FROM expanded_uk.policy p WHERE p.id=1;
$$;
CREATE FUNCTION expanded_uk.email_claim() RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE today date; stamp timestamptz; p expanded_uk.policy%ROWTYPE;
BEGIN
 SELECT * INTO p FROM expanded_uk.policy WHERE id=1 FOR UPDATE;
 stamp:=clock_timestamp();today:=(stamp AT TIME ZONE 'UTC')::date;
 IF NOT p.email_approved OR NOT p.approved OR p.state<>'ARMED' OR p.starts_at IS NULL OR p.ends_at IS NULL OR p.renewal_at IS NULL OR NOT(stamp>=p.starts_at AND stamp<p.ends_at AND stamp<p.renewal_at-interval '1 day')
 OR EXISTS(SELECT 1 FROM expanded_uk.runs WHERE day=today AND state='CLAIMED' AND deadline>stamp)
 OR EXISTS(SELECT 1 FROM expanded_uk.outbox WHERE day=today OR state<>'ACCEPTED') OR (SELECT count(*) FROM expanded_uk.outbox)>=7 THEN RETURN NULL; END IF;
 INSERT INTO expanded_uk.outbox(day,state,claimed_at) VALUES(today,'CLAIMED',stamp);
 RETURN jsonb_build_object('day',today,'state',COALESCE((SELECT state FROM expanded_uk.runs WHERE day=today),'NO_RUN'),
 'requests',COALESCE((SELECT dispatched FROM expanded_uk.runs WHERE day=today),0),
 'known_tokens',(SELECT COALESCE(sum(actual),0) FROM expanded_uk.attempts WHERE day=today),
 'unresolved',(SELECT count(*) FROM expanded_uk.attempts WHERE day=today AND (actual IS NULL OR accepted IS DISTINCT FROM true)),
 'screened',(SELECT count(*) FROM expanded_uk.private_evidence() WHERE day=today),
 'family_coverage',COALESCE((SELECT jsonb_agg(x ORDER BY x.family) FROM
 (SELECT f.family,f.category_group,COALESCE(a.accepted,false) AS search_accepted,count(e.id) AS visible_screens,
 count(e.id) FILTER(WHERE e.result_code='PRELIMINARY_DEMAND_REVIEW') AS preliminary
 FROM expanded_uk.families f JOIN expanded_uk.runs r ON r.campaign_day=f.campaign_day AND r.day=today
 LEFT JOIN expanded_uk.attempts a ON a.day=today AND a.step=f.search_step
 LEFT JOIN expanded_uk.private_evidence() e ON e.day=today AND e.family=f.family
 GROUP BY f.family,f.category_group,a.accepted) x),'[]'::jsonb),
 'preliminary',(SELECT count(*) FROM expanded_uk.private_evidence() WHERE day=today AND result_code='PRELIMINARY_DEMAND_REVIEW'),
 'seven_day_runs',(SELECT count(*) FROM expanded_uk.runs WHERE day BETWEEN today-6 AND today),
 'seven_day_tokens',(SELECT COALESCE(sum(actual),0) FROM expanded_uk.attempts WHERE day BETWEEN today-6 AND today),
 'seven_day_unresolved',(SELECT count(*) FROM expanded_uk.attempts WHERE day BETWEEN today-6 AND today AND (actual IS NULL OR accepted IS DISTINCT FROM true)));
END $$;
CREATE FUNCTION expanded_uk.email_settle(run_day date,is_accepted boolean) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF run_day IS NULL OR is_accepted IS NULL THEN RETURN false; END IF;
 PERFORM id FROM expanded_uk.policy WHERE id=1 FOR UPDATE;
 UPDATE expanded_uk.outbox SET state=CASE WHEN is_accepted THEN 'ACCEPTED' ELSE 'UNCONFIRMED' END,settled_at=clock_timestamp() WHERE day=run_day AND state='CLAIMED';
 RETURN FOUND;
END $$;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA expanded_uk FROM PUBLIC,monitor_ingestion,monitor_reader;
GRANT USAGE ON SCHEMA expanded_uk TO monitor_ingestion,monitor_reader;
GRANT EXECUTE ON FUNCTION expanded_uk.claim(),expanded_uk.authorize_send(date,integer,integer),expanded_uk.settle(date,integer,integer,boolean,text),expanded_uk.block(date),expanded_uk.finish(date,jsonb),expanded_uk.purge(),expanded_uk.email_claim(),expanded_uk.email_settle(date,boolean) TO monitor_ingestion;
GRANT EXECUTE ON FUNCTION expanded_uk.dashboard() TO monitor_reader;
COMMIT;
