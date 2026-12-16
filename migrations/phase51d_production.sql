-- One-time owner migration. Run the entire script in Neon SQL Editor.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
DO $$
BEGIN
 IF current_database() <> 'neondb' OR current_user <> 'neondb_owner' THEN
   RAISE EXCEPTION 'Wrong database or owner';
 END IF;
 IF to_regclass('public.phase51d_evidence') IS NOT NULL THEN
   RAISE EXCEPTION 'Evidence table already exists; inspect before proceeding';
 END IF;
 IF to_regclass('public.keepa_commissioning_requests') IS NULL THEN
   RAISE EXCEPTION 'Existing expenditure ledger not found';
 END IF;
 IF (SELECT count(*) FROM pg_roles WHERE rolname IN ('monitor_ingestion','monitor_reader','monitor_delivery') AND rolcanlogin AND NOT rolsuper AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolbypassrls) <> 3 THEN
   RAISE EXCEPTION 'Restricted role prerequisite failed';
 END IF;
END $$;
CREATE TABLE public.phase51d_evidence (
 id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{64}$'),
 asin text NOT NULL CHECK (asin ~ '^[A-Z0-9]{10}$'),
 kind text NOT NULL CHECK (kind IN ('DISCOVERY','HISTORY','COMPETITION','FINANCE','SOURCING')),
 source_ref text NOT NULL,
 collected timestamptz NOT NULL,
 expires timestamptz NOT NULL CHECK (expires > collected),
 payload text NOT NULL CHECK (octet_length(payload)<=2097152),
 digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
 CHECK ((payload::jsonb->>'evidence_kind' = 'SIMULATED') IS TRUE),
 CHECK ((payload::jsonb->'commercial_eligible' = 'false'::jsonb) IS TRUE),
 CHECK ((payload::jsonb->>'asin' = asin) IS TRUE),
 CHECK ((payload::jsonb->>'marketplace' = 'UK') IS TRUE),
 UNIQUE (asin,kind,source_ref,collected)
);
CREATE INDEX phase51d_evidence_asin_time ON public.phase51d_evidence (asin,collected);
REVOKE ALL ON TABLE public.phase51d_evidence FROM PUBLIC, monitor_ingestion, monitor_reader, monitor_delivery;
GRANT SELECT, INSERT ON TABLE public.phase51d_evidence TO monitor_ingestion;
GRANT SELECT ON TABLE public.phase51d_evidence TO monitor_reader;
DO $$
DECLARE r text; p text; expected boolean;
BEGIN
 FOREACH r IN ARRAY ARRAY['monitor_ingestion','monitor_reader','monitor_delivery'] LOOP
   IF NOT has_schema_privilege(r,'public','USAGE') OR has_schema_privilege(r,'public','CREATE') THEN
     RAISE EXCEPTION 'Unexpected schema privileges for %', r;
   END IF;
   FOREACH p IN ARRAY ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'] LOOP
     expected := (r='monitor_ingestion' AND p IN ('SELECT','INSERT')) OR (r='monitor_reader' AND p='SELECT');
     IF has_table_privilege(r,'public.phase51d_evidence',p) IS DISTINCT FROM expected THEN
       RAISE EXCEPTION 'Unexpected effective privilege: % %',r,p;
     END IF;
     IF has_table_privilege(r,'public.phase51d_evidence',p || ' WITH GRANT OPTION') THEN
       RAISE EXCEPTION 'Unexpected grant option: % %',r,p;
     END IF;
   END LOOP;
 END LOOP;
END $$;
COMMIT;
SELECT r AS role_name,
 has_table_privilege(r,'public.phase51d_evidence','SELECT') AS can_select,
 has_table_privilege(r,'public.phase51d_evidence','INSERT') AS can_insert,
 has_table_privilege(r,'public.phase51d_evidence','UPDATE') AS can_update,
 has_table_privilege(r,'public.phase51d_evidence','DELETE') AS can_delete,
 has_table_privilege(r,'public.phase51d_evidence','TRUNCATE') AS can_truncate
FROM unnest(ARRAY['monitor_ingestion','monitor_reader','monitor_delivery']) AS roles(r);
