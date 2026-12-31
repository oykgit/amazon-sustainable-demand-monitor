-- Supplier leads inherit the exact original evidence expiry and purge.
ALTER TABLE expanded_uk.evidence ADD COLUMN IF NOT EXISTS supplier_preview jsonb;
CREATE OR REPLACE FUNCTION expanded_uk.finish_with_supplier(run_day date,results jsonb,previews jsonb,supplier jsonb) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE entry jsonb; base jsonb; fee jsonb; idx integer; k text; state text;
 qty integer; price integer; stock integer; moq integer; goods bigint; ship integer; cash bigint; landed integer; net integer;
 common text[]:=ARRAY['status','supplier_item','price_pence','stock','moq','assortment'];
 calc text[]:=ARRAY['quantity','delivery_pence','capital_gbp_pence','capital_eur_cents','landed_pence','net_pence','roi_basis_points'];
BEGIN
 IF supplier IS NULL OR results IS NULL OR previews IS NULL
 OR jsonb_typeof(supplier)<>'array' OR jsonb_typeof(results)<>'array' OR jsonb_typeof(previews)<>'array' THEN RETURN false; END IF;
 IF jsonb_array_length(supplier)<>jsonb_array_length(results) OR jsonb_array_length(previews)<>jsonb_array_length(results)
 OR jsonb_array_length(supplier)>70 OR octet_length(supplier::text)>40000 THEN RETURN false; END IF;
 FOR idx IN 0..jsonb_array_length(supplier)-1 LOOP
  entry:=supplier->idx; base:=results->idx; fee:=previews->idx;
  IF entry='null'::jsonb THEN CONTINUE; END IF;
  IF jsonb_typeof(entry)<>'object' OR jsonb_typeof(entry->'status') IS DISTINCT FROM 'string'
  OR base->>'result_code' IS DISTINCT FROM 'PRELIMINARY_DEMAND_REVIEW' THEN RETURN false; END IF;
  state:=entry->>'status';
  IF state IN ('NO_EXACT_CATALOGUE_MATCH','CATALOGUE_MATCH_HELD','SUPPLIER_FEED_UNAVAILABLE','PRODUCT_IDENTIFIER_OR_PACK_HOLD') THEN
   IF (entry-'status')<>'{}'::jsonb THEN RETURN false; END IF;
   CONTINUE;
  END IF;
  IF state NOT IN ('EXACT_GTIN_CATALOGUE_LEAD','INDICATIVE_RESELLING_SCENARIO') OR NOT(entry ?& common)
  OR jsonb_typeof(entry->'assortment') IS DISTINCT FROM 'string' OR entry->>'assortment' NOT IN ('NO','ONE_UNVERIFIED','MULTIPLE_OR_YES','UNKNOWN')
  OR jsonb_typeof(entry->'supplier_item') IS DISTINCT FROM 'string' OR entry->>'supplier_item' !~ '^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$' THEN RETURN false; END IF;
  FOREACH k IN ARRAY common[3:5] LOOP
   IF jsonb_typeof(entry->k) IS DISTINCT FROM 'number' OR entry->>k !~ '^[0-9]{1,7}$' THEN RETURN false; END IF;
  END LOOP;
  price:=(entry->>'price_pence')::integer; stock:=(entry->>'stock')::integer; moq:=(entry->>'moq')::integer;
  IF price NOT BETWEEN 1 AND 100000 OR stock NOT BETWEEN 1 AND 1000000 OR moq NOT BETWEEN 1 AND 10000 OR stock<moq THEN RETURN false; END IF;
  IF state='EXACT_GTIN_CATALOGUE_LEAD' THEN
   IF (entry-common)<>'{}'::jsonb THEN RETURN false; END IF;
   CONTINUE;
  END IF;
  IF entry->>'assortment' NOT IN ('NO','ONE_UNVERIFIED') OR NOT(entry ?& calc) OR (entry-common-calc)<>'{}'::jsonb OR fee->>'status' IS DISTINCT FROM 'INDICATIVE_FEE_SCENARIO' THEN RETURN false; END IF;
  FOREACH k IN ARRAY calc LOOP
   IF jsonb_typeof(entry->k) IS DISTINCT FROM 'number' OR entry->>k !~ '^-?[0-9]{1,9}$' THEN RETURN false; END IF;
  END LOOP;
  qty:=(entry->>'quantity')::integer;
  IF qty NOT BETWEEN moq AND least(stock,1000) OR qty%moq<>0 OR qty NOT IN (moq,((10+moq-1)/moq)*moq,((25+moq-1)/moq)*moq) THEN RETURN false; END IF;
  goods:=price::bigint*qty; ship:=CASE WHEN goods>=7500 THEN 0 WHEN goods>=5000 THEN 795 ELSE 1295 END;
  cash:=ceil((goods+ship)::numeric*1.20)+100*qty;
  IF cash>80000 THEN RETURN false; END IF;
  landed:=ceil(cash::numeric/qty);
  net:=(fee->>'sale_pence')::integer-(fee->>'vat_scenario_pence')::integer-(fee->>'referral_pence')::integer-(fee->>'fulfilment_pence')::integer-(fee->>'extra_reserve_pence')::integer-landed;
  IF (entry->>'delivery_pence')::integer<>ship OR (entry->>'capital_gbp_pence')::bigint<>cash OR (entry->>'capital_eur_cents')::integer<>ceil(cash::numeric*1.25)
  OR (entry->>'landed_pence')::integer<>landed OR (entry->>'net_pence')::integer<>net
  OR (entry->>'roi_basis_points')::integer<>floor(net::numeric*10000/landed) THEN RETURN false; END IF;
 END LOOP;
 IF NOT expanded_uk.finish_with_previews(run_day,results,previews) THEN RETURN false; END IF;
 FOR idx IN 0..jsonb_array_length(supplier)-1 LOOP
  entry:=supplier->idx; base:=results->idx;
  IF entry='null'::jsonb THEN CONTINUE; END IF;
  UPDATE expanded_uk.evidence SET supplier_preview=entry WHERE day=run_day AND asin=base->>'asin' AND result_code='PRELIMINARY_DEMAND_REVIEW' AND supplier_preview IS NULL;
  IF NOT FOUND THEN RAISE EXCEPTION 'SUPPLIER_BINDING'; END IF;
 END LOOP;
 RETURN true;
END $$;
REVOKE ALL ON FUNCTION expanded_uk.finish_with_supplier(date,jsonb,jsonb,jsonb) FROM PUBLIC,monitor_reader,monitor_ingestion;
GRANT EXECUTE ON FUNCTION expanded_uk.finish_with_supplier(date,jsonb,jsonb,jsonb) TO monitor_ingestion;
CREATE OR REPLACE FUNCTION expanded_uk.email_claim_with_supplier() RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE payload jsonb; summary jsonb; n integer;
BEGIN
 payload:=expanded_uk.email_claim_with_audit();
 IF payload IS NULL THEN RETURN NULL; END IF;
 SELECT COALESCE(jsonb_object_agg(status,c),'{}'::jsonb),COALESCE(sum(c),0) INTO summary,n
 FROM (SELECT supplier_preview->>'status' AS status,count(*) AS c FROM expanded_uk.private_evidence()
 WHERE day=(payload->>'day')::date AND supplier_preview IS NOT NULL GROUP BY supplier_preview->>'status') s;
 IF n<=(payload->>'preliminary')::integer THEN RETURN payload||jsonb_build_object('supplier_counts',summary); END IF;
 RETURN payload;
END $$;
REVOKE ALL ON FUNCTION expanded_uk.email_claim_with_supplier() FROM PUBLIC,monitor_reader,monitor_ingestion;
GRANT EXECUTE ON FUNCTION expanded_uk.email_claim_with_supplier() TO monitor_ingestion;
