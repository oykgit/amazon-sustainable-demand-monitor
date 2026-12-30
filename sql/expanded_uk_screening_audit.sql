-- Additive, no new evidence storage. Install only after disposable DB tests.
BEGIN;
CREATE FUNCTION expanded_uk.email_claim_with_audit() RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE payload jsonb; summary jsonb; total integer; passed integer;
BEGIN
  -- Keep the exact existing claim and outbox safety rules. Never claim twice.
  payload := expanded_uk.email_claim();
  IF payload IS NULL THEN RETURN NULL; END IF;
  SELECT COALESCE(jsonb_object_agg(result_code,n),'{}'::jsonb),
         COALESCE(sum(n),0), COALESCE(sum(n) FILTER
         (WHERE result_code='PRELIMINARY_DEMAND_REVIEW'),0)
  INTO summary,total,passed
  FROM (SELECT result_code,count(*) AS n FROM expanded_uk.private_evidence()
        WHERE day=(payload->>'day')::date GROUP BY result_code) AS counts;
  -- Evidence may expire between statements. Do not imply mismatched counts.
  IF total=(payload->>'screened')::integer AND passed=(payload->>'preliminary')::integer
  THEN RETURN payload || jsonb_build_object('rejection_counts',summary); END IF;
  RETURN payload;
END $$;
REVOKE ALL ON FUNCTION expanded_uk.email_claim_with_audit() FROM PUBLIC,monitor_reader;
GRANT EXECUTE ON FUNCTION expanded_uk.email_claim_with_audit() TO monitor_ingestion;
COMMIT;
