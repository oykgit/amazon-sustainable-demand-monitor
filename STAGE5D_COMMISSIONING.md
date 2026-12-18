# Stage 5D — Controlled Keepa API commissioning, offline acceptance

Add these six files at their exact paths on main, preserving existing code.
No replacements. Don't configure new secrets, execute the SQL on Neon, or subscribe
until this offline package has passed and the separate activation review has cleared.
Run **Stage 5D - Keepa commissioning offline acceptance** manually.
Expected 108 tests: 34 (5B) + 32 (5C) + 33 (5D mock) + 9 (disposable PostgreSQL).
Check ALL_LIVE_LATCHES_DISARMED and OFFLINE_COMMISSIONING_READY.
Download stage5d-commissioning-evidence. Artifact presence alone is insufficient.

## Scope and safeguards

- Dedicated one-time verification only; the fixed UK category endpoint uses
  root lookup then the five Stage 5C candidate IDs with parent chains.
- The documented combined token expenditure is 2. A committed, single-use
  reservation of 2 precedes either call. The SQL function atomically claims
  one row and cannot claim again; a crash, error or uncertain cost is not retried.
  A reservation is an application control, not a provider-enforced charge ceiling.
- The private transport uses fixed HTTPS host and endpoint, certificate validation,
  bounded compressed/decompressed response sizes, no redirects and no retry.
  The clock/authorization is rechecked after TLS connection. The socket and elapsed
  limits are not an absolute OS-level deadline for DNS or a blocking read.
- The root response must show UK roots and enough balance for the second lookup.
  Negative, missing or invalid balance and unexpected cost stop the run.
- Separate approval and cost/terms attestations, short expiry, hard code release
  lock, workflow approval text and explicit environment flag are planned.
- The proposed SQL creates a disarmed one-row ledger under a dedicated schema,
  grants the existing monitor_ingestion role only execution on fixed transition
  functions, and stores operational accounting only. No raw provider data or
  category metadata is stored. The role may invoke the functions but cannot
  modify the table or reset a claim directly. Privileged database owners remain
  trusted. This is separate from the Stage 4 research ledger because this pilot
  is a different one-time request scope and Stage 4 remains hard-disarmed.
- The live function is hard-disarmed and no live workflow is installed. The
  separate proposed secrets STAGE5D_KEEPA_API_KEY and STAGE5D_LEDGER_URL are
  deliberately not read in the offline workflow. Never enter a key in repository
  files, logs, dashboard or chat. Do not configure the legacy KEEPA_API_KEY or
  RESEARCH_PROVIDER_NETWORK_ENABLED for this pilot. No production changes.
- The report shows only synthetic results. Live code, once separately reviewed,
  would emit a fixed status and transient accounting/mapping counts, not raw
  provider results. Private auditable normalized category evidence and its
  retention/expiry policy must be agreed and implemented before actual live release;
  otherwise the live result cannot establish an approved registry. No commercial
  discovery, category registration, email, product purchase or deployment.
- No current subscription, key, entitlement, terms or balance is assumed verified.
  Before activation, confirm current subscription and permitted use/retention,
  review the hosted PostgreSQL tests, verify least-privilege Neon migration and
  role grants, prepare private evidence handling, and separately approve the
  actual two-token pilot. Never clear a claimed/blocked row to retry.

Official contract reviewed 2026-12-18:
https://keepa.com/api-docs/category-lookup.html
https://keepa.com/api-docs/request-basics.html
https://keepa.com/api-docs/plans-tokens.html

Local tests cover mocked HTTP and orchestration. PostgreSQL tests are not run
locally if the required server/driver are unavailable; hosted success is required.
The hosted workflow uses a literal loopback-only disposable test DSN and no
production credentials. Do not point these tests at Neon.
