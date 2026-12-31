-- Additive, private per-candidate evidence, no additional Keepa permits.
BEGIN;
ALTER TABLE expanded_uk.evidence ADD COLUMN IF NOT EXISTS puckator_preview jsonb;
CREATE OR REPLACE FUNCTION expanded_uk.finish_with_multi_supplier(run_day date,results jsonb,previews jsonb,supplier jsonb,puckator jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE entry jsonb; base jsonb; idx integer; k text; state text;
 common text[]:=ARRAY['status','supplier_item','price_pence','stock','order_increment'];
BEGIN
 IF puckator IS NULL OR results IS NULL OR jsonb_typeof(puckator)<>'array' OR jsonb_typeof(results)<>'array' THEN RETURN false; END IF;
 IF jsonb_array_length(puckator)<>jsonb_array_length(results) OR jsonb_array_length(puckator)>70 OR octet_length(puckator::text)>40000 THEN RETURN false; END IF;
 FOR idx IN 0..jsonb_array_length(puckator)-1 LOOP
  entry:=puckator->idx; base:=results->idx;
  IF entry='null'::jsonb THEN CONTINUE; END IF;
  IF jsonb_typeof(entry)<>'object' OR jsonb_typeof(entry->'status') IS DISTINCT FROM 'string'
   OR base->>'result_code' IS DISTINCT FROM 'PRELIMINARY_DEMAND_REVIEW' THEN RETURN false; END IF;
  state:=entry->>'status';
  IF state IN ('NO_EXACT_CATALOGUE_MATCH','CATALOGUE_MATCH_HELD','SUPPLIER_FEED_UNAVAILABLE','PRODUCT_IDENTIFIER_OR_PACK_HOLD') THEN
   IF (entry-'status')<>'{}'::jsonb THEN RETURN false; END IF;
   CONTINUE;
  END IF;
  IF state<>'EXACT_GTIN_CATALOGUE_LEAD' OR NOT(entry ?& common) OR (entry-common)<>'{}'::jsonb
   OR jsonb_typeof(entry->'supplier_item') IS DISTINCT FROM 'string'
   OR entry->>'supplier_item' !~ '^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$' THEN RETURN false; END IF;
  FOREACH k IN ARRAY common[3:5] LOOP
   IF jsonb_typeof(entry->k) IS DISTINCT FROM 'number' OR entry->>k !~ '^[0-9]{1,7}$' THEN RETURN false; END IF;
  END LOOP;
  IF (entry->>'price_pence')::integer NOT BETWEEN 1 AND 100000 OR (entry->>'stock')::integer NOT BETWEEN 1 AND 1000000
   OR (entry->>'order_increment')::integer NOT BETWEEN 1 AND 10000
   OR (entry->>'stock')::integer<(entry->>'order_increment')::integer THEN RETURN false; END IF;
 END LOOP;
 IF NOT expanded_uk.finish_with_supplier(run_day,results,previews,supplier) THEN RETURN false; END IF;
 FOR idx IN 0..jsonb_array_length(puckator)-1 LOOP
  entry:=puckator->idx; base:=results->idx;
  IF entry='null'::jsonb THEN CONTINUE; END IF;
  UPDATE expanded_uk.evidence SET puckator_preview=entry WHERE day=run_day AND asin=base->>'asin'
   AND result_code='PRELIMINARY_DEMAND_REVIEW' AND puckator_preview IS NULL;
  IF NOT FOUND THEN RAISE EXCEPTION 'PUCKATOR_BINDING'; END IF;
 END LOOP;
 RETURN true;
END $$;
REVOKE ALL ON FUNCTION expanded_uk.finish_with_multi_supplier(date,jsonb,jsonb,jsonb,jsonb) FROM PUBLIC,monitor_reader,monitor_ingestion;
GRANT EXECUTE ON FUNCTION expanded_uk.finish_with_multi_supplier(date,jsonb,jsonb,jsonb,jsonb) TO monitor_ingestion;
COMMIT;
