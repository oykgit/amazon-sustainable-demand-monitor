-- Additive migration. Does not purge any records or activate research.
BEGIN;
CREATE TABLE public.stage4_retention_audit (
    utc_day date PRIMARY KEY,
    last_checked_at timestamptz NOT NULL,
    deleted_count bigint NOT NULL CHECK(deleted_count>=0),
    due_remaining bigint NOT NULL CHECK(due_remaining>=0)
);
REVOKE ALL ON public.stage4_retention_audit FROM PUBLIC;
-- No caller-supplied timestamp, scope, identifiers, or SQL.
-- Lock in the same order as acquisition. Retention uses the database clock.
CREATE FUNCTION public.stage4_purge_expired()
RETURNS TABLE(deleted_count bigint,due_remaining bigint)
LANGUAGE sql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $retention$
WITH locked AS MATERIALIZED (
    SELECT id FROM public.stage4_pilot_control WHERE id=1 FOR UPDATE
), cutoff AS MATERIALIZED (
    SELECT statement_timestamp() AS ts,
           (SELECT count(*) FROM locked) AS lock_count,
           (SELECT retention_end::timestamptz FROM public.stage4_research_policy WHERE id=1) AS policy_end
), due AS MATERIALIZED (
    SELECT c.asin FROM public.stage4_candidates c CROSS JOIN cutoff t
    WHERE t.lock_count>=0 AND (c.expires::timestamptz<=t.ts OR t.policy_end<=t.ts)
), purged AS (
    DELETE FROM public.stage4_candidates c USING due
    WHERE c.asin=due.asin RETURNING 1
), totals AS (
    SELECT (SELECT count(*) FROM purged) AS deleted,
           (SELECT count(*) FROM due)-(SELECT count(*) FROM purged) AS remaining
), audited AS (
    INSERT INTO public.stage4_retention_audit AS audit
      (utc_day,last_checked_at,deleted_count,due_remaining)
    SELECT (t.ts AT TIME ZONE 'UTC')::date,t.ts,x.deleted,x.remaining FROM totals x CROSS JOIN cutoff t
    ON CONFLICT(utc_day) DO UPDATE SET
      last_checked_at=GREATEST(audit.last_checked_at,EXCLUDED.last_checked_at),
      deleted_count=audit.deleted_count+EXCLUDED.deleted_count,
      due_remaining=EXCLUDED.due_remaining
    RETURNING 1
)
SELECT x.deleted,x.remaining FROM totals x CROSS JOIN audited
$retention$;
REVOKE ALL ON FUNCTION public.stage4_purge_expired() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.stage4_purge_expired() TO monitor_ingestion;
CREATE VIEW public.stage4_retention_status AS
SELECT last_checked_at,deleted_count,due_remaining
FROM public.stage4_retention_audit ORDER BY utc_day DESC LIMIT 1;
REVOKE ALL ON public.stage4_retention_status FROM PUBLIC;
GRANT SELECT ON public.stage4_retention_status TO monitor_reader,monitor_ingestion;
COMMIT;
