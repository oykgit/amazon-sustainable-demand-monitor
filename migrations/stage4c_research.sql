-- REVIEW ONLY. No control row, no activation, no seed categories.
-- Apply only after separate production migration authorization.
BEGIN;
SET LOCAL search_path TO public;

CREATE TABLE stage4_pilot_control (
    id INTEGER PRIMARY KEY CHECK (id=1),
    start_utc TEXT NOT NULL,
    renewal_utc TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('TEST_ONLY','DISARMED','LIVE_APPROVED')),
    cost_verified INTEGER NOT NULL CHECK (cost_verified IN (0,1)),
    retention_verified INTEGER NOT NULL CHECK (retention_verified IN (0,1)),
    balance INTEGER NOT NULL CHECK (balance>=0)
);
CREATE TABLE stage4_pilot_requests (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('finder','history')),
    fingerprint TEXT NOT NULL UNIQUE,
    created TEXT NOT NULL,
    day TEXT NOT NULL,
    reserved INTEGER NOT NULL CHECK(reserved=12),
    actual INTEGER CHECK(actual>=0),
    state TEXT NOT NULL CHECK(state IN ('CLAIMED','COMPLETE','UNCERTAIN','OVERRUN')),
    UNIQUE(day,kind)
);

CREATE TABLE stage4_research_policy (
 id INTEGER PRIMARY KEY CHECK(id=1),
 provenance TEXT NOT NULL CHECK(provenance IN ('FIXTURE_ONLY','PROVIDER_APPROVED')),
 terms_reference TEXT NOT NULL,
 retention_end TEXT NOT NULL
);
CREATE TABLE stage4_categories (
 category BIGINT PRIMARY KEY CHECK(category>0)
);
CREATE TABLE stage4_candidates (
 asin TEXT PRIMARY KEY,
 first_claim TEXT NOT NULL REFERENCES stage4_pilot_requests(id),
 first_seen TEXT NOT NULL,
 expires TEXT NOT NULL,
 provenance TEXT NOT NULL CHECK(provenance IN ('FIXTURE_ONLY','PROVIDER_APPROVED')),
 history_claim TEXT REFERENCES stage4_pilot_requests(id),
 state TEXT NOT NULL CHECK(state IN ('PENDING','REQUESTED','MISSING','HELD','ASSESSED')),
 assessment TEXT,
 source_digest TEXT
);

REVOKE ALL ON stage4_pilot_control,stage4_pilot_requests,stage4_research_policy,stage4_categories,stage4_candidates FROM PUBLIC;
GRANT SELECT ON stage4_pilot_control,stage4_pilot_requests,stage4_research_policy,stage4_categories,stage4_candidates TO monitor_ingestion;
GRANT UPDATE(balance) ON stage4_pilot_control TO monitor_ingestion;
GRANT INSERT ON stage4_pilot_requests TO monitor_ingestion;
GRANT UPDATE(state,actual) ON stage4_pilot_requests TO monitor_ingestion;
GRANT INSERT ON stage4_candidates TO monitor_ingestion;
GRANT UPDATE(state,history_claim,assessment,source_digest) ON stage4_candidates TO monitor_ingestion;
-- No direct reader or delivery access to provider evidence until approved retention
-- handling and authenticated report integration are commissioned.
COMMIT;
