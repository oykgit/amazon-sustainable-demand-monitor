# Phase 5.13 — Expanded acceptance and commissioning boundary

The manual/PR acceptance workflow runs the full repository test suite with disposable PostgreSQL, explicit offline flags, no production secrets, and real Streamlit authentication and integrated-workspace tests. It checks core storage replay, all 15 integrated fixture stages, manifest integrity and duplicate-notification suppression. It refuses unexpected skipped tests and a regression below the conservative 3,000 passing-case floor. Pre-existing, explicitly identified legacy database-test skips are recorded, not represented as passes. A successful result is OFFLINE_SYSTEM_ACCEPTANCE_PASSED, never production readiness.

## Run

GitHub Actions → Phase 5.13 - Expanded offline system acceptance → Run workflow (after merge). Review the full regression log, XML, acceptance report and replay artifacts. A failed or missing result is a hold. Download the evidence before its seven-day expiration. No schedule is added and no existing workflow, application, database grants, or scheduler settings are changed.

## Separate commissioning gates

1. Confirm provider contracts, permitted data/derived-data rights, exact marketplace and retention/deletion obligations, quotas and costs. Confirm actual automated data transport and independently labelled sentiment evaluation. No scraping or unsupported provider data. No subscription until owner approval.
2. With separately approved access, test production least privilege, TLS, privacy, expiry/deletion and recovery. Confirm permanent scheduler execution/reconciliation, delivery ledger, actual approved email delivery and private dashboard. Retain sanitized evidence; never record secrets.
3. Only after these prerequisites, propose a capped one-month UK research pilot (not a purchase program): confirm provider monthly cost, renewal/cancellation date, exact endpoint token costs, shared daily limits, and a hard total spend limit. Do not start until explicitly approved. Collect genuine permitted 12-month historical evidence, validate fees and supplier costs, record coverage and confidence. Retain the EUR500–1000 capital budget and reserve; exclude human/animal ingestibles.
4. Assess evidence coverage, freshness, costs and commercial candidates at the end of the pilot. Insufficient evidence stays pending. No automatic external RFQ, sample, order, listing, advertising, or purchase. Owner separately approves each commercial commitment. Profit is not assured.

The acceptance report's pending gates are deliberately permanent in the offline workflow: only a separately evidenced production commissioning process can close them.
