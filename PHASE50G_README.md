# Phase 5.0G — Persistent notification rehearsal

Add the four package files at their exact paths on main. Run the manually triggered Phase 5.0G workflow. It runs the previous 193 tests, 16 local-ledger tests and one required disposable PostgreSQL test. The expected total is 210 passing tests. The artifact `phase50g-notification-evidence` includes 13 test logs, one JSON report and the SQLite rehearsal database (15 files). Upload the ZIP for audit. No production environment variables or secrets are required.

## Scope
This is an isolated **simulation-only** outbox. The PostgreSQL test uses the same SQL as the SQLite rehearsal and a disposable service on localhost, not Neon. No production migrations, email calls, provider calls, live data or purchases occur. The adapter creates a Brevo-shaped preview with deliberately invalid addresses, not a live transport. The existing reporting engine's 15 notifications are imported directly; the historical reporting cohort remains separate from the Phase 5.0 product cohort. Weekly reports are snapshots, not weekly trend analysis.

## State machine
READY -> CLAIMED (atomic conditional update committed before mock transport) -> MOCK_ACCEPTED or REVIEW_REQUIRED. MOCK_ACCEPTED -> MOCK_DELIVERED only after matching simulated evidence. Interrupted CLAIMED and REVIEW_REQUIRED rows are never automatically reclaimed. Claims prevent multiple workers from processing the same notification identity; they do not prove exactly-once external delivery. A crash between an external acceptance and a database commit would require reconciliation, not automatic retry. Same ID with different content returns IDENTITY_CONTENT_CONFLICT; the original payload is preserved. Periodic identities intentionally represent one snapshot per period. The file-based rehearsal requires a new output directory for each run.

## Production blockers
Neon schema and least-privilege role review, actual Brevo/Render integration and provider acceptance/delivery reconciliation, authorized genuine commercial report source, schedule commissioning and shared operational monitoring. Do not execute the schema against production Neon yet. No live sender is included; the existing verified recipient and sender configuration must be reused only after authorization. Never expose API credentials. Real delivery may be delayed or fail after provider acceptance. No automatic replay of ambiguous sends.

Brevo API contract reference: https://developers.brevo.com/reference/send-transac-email
