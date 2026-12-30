-- Additive, same retention as original screens. No new provider authorization.
ALTER TABLE expanded_uk.evidence ADD COLUMN IF NOT EXISTS commercial_preview jsonb;
CREATE OR REPLACE FUNCTION expanded_uk.finish_with_previews(run_day date,results jsonb,previews jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE entry jsonb; base jsonb; idx integer; k text; state text; row_id integer;
 keys text[]:=ARRAY['status','sale_pence','current_price_pence','referral_pence','fulfilment_pence','vat_scenario_pence','extra_reserve_pence','target_contribution_pence','max_landed_pence'];
BEGIN
 IF previews IS NULL OR results IS NULL OR jsonb_typeof(previews)<>'array' OR jsonb_typeof(results)<>'array'
 OR jsonb_array_length(previews)<>jsonb_array_length(results) OR jsonb_array_length(previews)>70 OR octet_length(previews::text)>40000 THEN RETURN false; END IF;
 FOR idx IN 0..jsonb_array_length(previews)-1 LOOP
  entry:=previews->idx; base:=results->idx;
  IF entry='null'::jsonb THEN CONTINUE; END IF;
  IF jsonb_typeof(entry)<>'object' OR jsonb_typeof(entry->'status') IS DISTINCT FROM 'string' THEN RETURN false; END IF;
  state:=entry->>'status';
  IF state='INDICATIVE_FEE_SCENARIO' THEN
   IF base->>'result_code' IS DISTINCT FROM 'PRELIMINARY_DEMAND_REVIEW' OR NOT(entry ?& keys) OR (entry-keys)<>'{}'::jsonb THEN RETURN false; END IF;
   FOREACH k IN ARRAY keys[2:9] LOOP
    IF jsonb_typeof(entry->k) IS DISTINCT FROM 'number' OR entry->>k !~ '^[0-9]{1,4}$' THEN RETURN false; END IF;
   END LOOP;
   IF (entry->>'sale_pence')::integer NOT BETWEEN 500 AND 3000 OR (entry->>'current_price_pence')::integer NOT BETWEEN 500 AND 3000
   OR (entry->>'sale_pence')::integer<>least((entry->>'current_price_pence')::integer,(base->>'price_pence')::integer)
   OR (entry->>'referral_pence')::integer NOT BETWEEN 1 AND (entry->>'current_price_pence')::integer
   OR (entry->>'fulfilment_pence')::integer NOT BETWEEN 1 AND 3000
   OR (entry->>'vat_scenario_pence')::integer<>ceil((entry->>'sale_pence')::numeric/6)
   OR (entry->>'extra_reserve_pence')::integer<>ceil((entry->>'sale_pence')::numeric/10)+50
   OR (entry->>'target_contribution_pence')::integer<>ceil((entry->>'sale_pence')::numeric/5)
   OR (entry->>'max_landed_pence')::integer<>greatest(0,(entry->>'sale_pence')::integer-(entry->>'referral_pence')::integer-(entry->>'fulfilment_pence')::integer-(entry->>'vat_scenario_pence')::integer-(entry->>'extra_reserve_pence')::integer-(entry->>'target_contribution_pence')::integer)
   THEN RETURN false; END IF;
  ELSIF (entry-'status')<>'{}'::jsonb THEN RETURN false;
  ELSIF state='FEE_EVIDENCE_UNAVAILABLE' THEN
   IF base->>'result_code' IS DISTINCT FROM 'PRELIMINARY_DEMAND_REVIEW' THEN RETURN false; END IF;
  ELSIF state IN ('IDENTITY_HOLD','PARENT_REDIRECT_OR_IDENTITY_HOLD','VARIANT_METADATA_HOLD','VARIANT_HISTORY_HOLD','VARIANT_PARENT_CHANGE_OR_HISTORY_HOLD','VARIANT_MONTHLY_SOLD_EVIDENCE_HOLD','VARIANT_HISTORY_REVIEW_READY','VARIANT_PRICE_RANK_REVIEW_HOLD','FAMILY_HOLD','ADULT_STATUS_HOLD','RISK_HOLD','METADATA_HOLD','CATEGORY_REVIEW_HOLD','MATERIAL_OR_USE_REVIEW_HOLD','VARIANT_OR_REDIRECT_HOLD') THEN
   IF base->>'result_code' IS DISTINCT FROM 'VARIANT_OR_REDIRECT_HOLD' THEN RETURN false; END IF;
  ELSE RETURN false;
  END IF;
 END LOOP;
 IF NOT expanded_uk.finish(run_day,results) THEN RETURN false; END IF;
 -- Link exact ASIN for demand passes; held identifiers never stored. For
 -- variant hold counts, allocate one anonymous matching family/result row.
 FOR idx IN 0..jsonb_array_length(previews)-1 LOOP
  entry:=previews->idx; base:=results->idx;
  IF entry='null'::jsonb THEN CONTINUE; END IF;
  SELECT id INTO row_id FROM expanded_uk.evidence WHERE day=run_day AND family=base->>'family'
   AND result_code=base->>'result_code' AND asin IS NOT DISTINCT FROM base->>'asin'
   AND commercial_preview IS NULL ORDER BY id LIMIT 1;
  IF NOT FOUND THEN RAISE EXCEPTION 'PREVIEW_BINDING'; END IF;
  UPDATE expanded_uk.evidence SET commercial_preview=entry WHERE id=row_id;
 END LOOP;
 RETURN true;
END $$;
REVOKE ALL ON FUNCTION expanded_uk.finish_with_previews(date,jsonb,jsonb) FROM PUBLIC,monitor_reader,monitor_ingestion;
GRANT EXECUTE ON FUNCTION expanded_uk.finish_with_previews(date,jsonb,jsonb) TO monitor_ingestion;
