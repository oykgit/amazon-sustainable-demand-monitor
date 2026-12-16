-- Test schema only. Production application and role grants require separate approval.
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
