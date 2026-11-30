# Phase 4.2 — operational reporting preview

Offline only. The recommendation engine is executed, not read from a canned report. Queue and snapshot publication and preview ledger inserts share a transaction; daily conflicting snapshots fail closed. Existing queue state is preserved. Daily, ISO-week snapshot and readiness-gate notices are deduplicated. No qualifying opportunity alerts are emitted because live opportunities are forbidden. This is not a real weekly performance aggregation or a delivery outbox. No email transport is invoked.

SQLite preview and disposable PostgreSQL use the same implementation. The workflow is configured for 08:55 UTC daily and manual runs. Its database is destroyed after execution; neither cross-workflow persistence nor live Neon deployment is implemented. The dashboard recomputes a temporary SQLite preview and does not read the workflow artifact. The existing navigation and earlier previews remain unchanged.

## Remaining operational design and deployment gates
- Provision isolated Neon schema and role grants using administrator-approved migration; test least privilege, rollback, restore and cross-run persistence before enabling it. Do not copy the disposable PostgreSQL credentials to Neon.
- Connect the persistent scheduler to authorized evidence refresh; preserve lease and quota limits, do not mark a synthetic replay as a real refresh.
- Implement durable report delivery ledger and a Brevo delivery worker using existing credential configuration and an explicit authorization flag. Ambiguous delivery must be reconciled, not automatically resent. Test with a mock before any actual send. Weekly historical aggregation and opportunity alerts require further implementation.
- Connect dashboard to persistent read-only results; enforce freshness and scope.
- All external market evidence and purchasing remain disabled. No paid subscriptions needed for this patch.

Run Phase 4.2 Automation and Reporting Tests in Actions; download phase42-operations-evidence. Expected selected regression count 1447 (1422 prior + 25 new). PostgreSQL parity requires the disposable service. Never interpret a successful preview as completion of the operational gates.
