# Stage 5E — Production activation readiness

Add the seven files at their exact paths on main. Do not replace existing files.
The offline workflow is **Stage 5E - Activation and private retention acceptance**.
Expect 127 tests: 34 (5B) + 32 (5C) + 33 (5D mock) + 15 (5E mock) + 13 (5E PostgreSQL).
The 5D PostgreSQL suite passed previously; 5E uses a fresh database and applies both
migrations. Expected OFFLINE_ACTIVATION_READY and EXISTING_LIVE_RESEARCH_LATCHES_DISARMED.
Download stage5e-activation-evidence. No provider or production credentials are used.
Local mock suites pass; PostgreSQL execution requires hosted acceptance.

## Credential preparation (owner only; no API call)

In GitHub Settings > Secrets and variables > Actions > Secrets, add
STAGE5D_KEEPA_API_KEY using your active API key, and STAGE5D_LEDGER_URL using
the existing restricted Neon monitor_ingestion/neondb connection URL (not admin).
Do not disclose either secret in chat, logs or source files. If configuring now,
keep both repository variables STAGE5E_CATEGORY_ENABLED and STAGE5E_RETENTION_ENABLED
absent or false. Do not add the Keepa key to Render or the legacy KEEPA_API_KEY.
These separate secret names prevent accidental legacy dashboard activation.
Ensure no other app or user consumes this API key during the one-time probe.

## Initial activation (WAIT for offline acceptance and explicit terms review)

1. Review the current accepted API terms, permitted internal/hosted storage,
   retention/deletion including Neon PITR/backups, subscription renewal timestamp
   and the documented request cost. No assumed license or retention right.
2. As the Neon owner, apply the existing sql/stage5d_commissioning.sql and then
   sql/stage5e_private_evidence.sql to production only after review. The SQL
   creates disarmed control rows; no category rows, provider requests or orders.
   Use the same trusted owner for both migrations; both roles must preexist.
   No live activation SQL is included until the date/terms are reviewed.
3. Independently verify grants, role and state. No direct ingestion table
   access and no old Stage 5D ledger function access after the second migration.
4. Only after permission review, enable STAGE5E_RETENTION_ENABLED and run the
   controlled workflow with operation purge. Confirm PRIVATE_RETENTION_CHECKED.
   Scheduled cleanup is every ten minutes while enabled; disable after evidence
   has been purged and verification is finished. Do not depend on scheduler
   timeliness as a guarantee of physical deletion. Monitor actual runs and
   ensure backup/PITR retention complies; logical expiry is not backup erasure.
5. Owner arms the singleton Stage 5D/5E control with the reviewed exact
   UTC dates, license reference and >=2 token balance. No renewal beyond
   subscription expiry minus one day. The approval window is at most 24 hours.
   Evidence is limited to 24 hours, or the narrower approved deadline.
   A recent successful purge (within 30 minutes) is mandatory before dispatch.
6. Only with approval, set STAGE5E_CATEGORY_ENABLED=true. Manually run
   **Stage 5E - Controlled category verification and retention**, operation
   verify, approval AUTHORIZE_TWO_KEEPA_LOOKUPS, on main. Never rerun if claimed,
   uncertain, or completed. No automated verification requests; schedule only purges.
7. Check only the fixed workflow status, then privately inspect
   SELECT * FROM stage5e.read_private_evidence(); through the restricted reader
   (or owner). No raw provider data in public Actions logs or artifacts.
   Structural matches need operator audit; verified categories are not
   automatically registered. Disable the category flag immediately after the run.

## Boundaries

The prior Stage 4 and 5D live locks remain false. Stage 5E separately admits only
the two one-time UK category lookup requests, never Finder/history or other
commercial research. It reuses Stage 5D's fixed TLS transport and preserves the
independent durable reservation. The private evidence write and final token
settlement share a single transaction. Failure blocks replay. No raw bodies,
credentials, product metadata or price data are retained. The metadata is an
application record, not cryptographic proof of provider origin. Disposable PG
tests use synthetic bytes and a literal loopback DSN. No production writes or
actual Keepa calls were performed in local/offline tests. Database owners and
the trusted workflow code remain security-critical. Earlier 5A email uncertainty
and commercial readiness are separate.

Primary contract: https://keepa.com/api-docs/category-lookup.html
https://keepa.com/api-docs/request-basics.html
https://keepa.com/api-docs/plans-tokens.html
