# Phase 5.1D.1 — production commissioning

One-time manual installation only. No Keepa requests, no recurring workflow, no admin secret in GitHub workflow. Requires the corrected phase51b_production_check.py from the TLS repair and phase51d_storage.py from Phase 5.1D.

1. Add all four files to main. Do not execute migration in a workflow.
2. In Neon SQL Editor select the existing production branch, neondb database, neondb_owner role. Run the entire migrations/phase51d_production.sql script together. It deliberately refuses to run if the table already exists. On error, stop; if necessary execute ROLLBACK; do not blindly rerun. Confirm the role matrix: ingestion SELECT/INSERT only, reader SELECT only, delivery none. The existing expenditure ledger is not modified.
3. Run Phase 5.1D.1 - Production evidence storage verification manually in GitHub Actions on main. Existing DATABASE_INGESTION_URL and DATABASE_READER_URL secrets are used with verify-full TLS via the corrected Phase 5.1B helper. The check inserts one unique synthetic probe, verifies its round trip and expiry withholding, probes permission denial using savepoints, rolls back and verifies absence using reader. Download phase51d-production-evidence and return it for review.
4. Expected status PRODUCTION_EVIDENCE_STORAGE_VERIFIED. Any other status blocks commissioning. This does not authorize genuine data ingestion or commercial launch.

The table is simulation-only. Direct SQL SELECT by authorized roles does not enforce expiry; the application view() does. Do not store genuine provider records until licensing, retention/deletion, and restricted serving design have been reviewed. The migration is permanent DDL; the verification probe is rollback-only. No automatic deletion or cleanup is enabled. No changes to Render, Cloudflare or existing ledger.
