# Stage 4 — Controlled Amazon UK data pilot (preparation only)
Date: 2026-12-18. Baseline: ceb7837aaee35a73953d51f4da339c27372ab46f.

**HOLD — no subscription, provider API traffic, production data changes or purchasing authorized.**
This is an offline policy proposal, not a production readiness certificate.

## Baseline and blockers
- Stage 3 established offline acceptance (4,180 passed, 109 subtests, 39 documented skips, 0 failures). Stage 2D still needs unattended regression and observer evidence; the next due observations are December 19 at 07:23 and 10:43 UTC. Do not manually trigger as a substitute.
- Recheck authenticated dashboard, scheduler reconciliation and notification recovery.
- phase51b_keepa, phase51b_campaign, phase51c_retrieval and phase51g_operation are simulation-only. phase51d_storage is local synthetic storage, not a live ingestion path.
- Existing shared budget is daily: 2 calls / 24 tokens, 12 reserved per call. Stage 4 adds a proposed cumulative envelope, not a deployed enforcement mechanism.

## Proposed campaign
- Amazon UK only, non-ingestible products; unknown category, compliance or evidence remains held. Initial discovery price band £8–£35 (screening assumption, not an absolute business rule).
- Start at UTC midnight after explicit approval and readiness. Stop at earlier of 30 days or 24 hours before verified billing renewal. No automatic extension.
- At most one finder page (50 ASINs) and one history batch (10 ASINs) per UTC day. Reserve 12 tokens per call; 2 calls / 24 tokens per day; 60 calls / 720 reserved tokens overall. No automatic retries or higher-cost options. Some days may have zero calls. No assumption of unique results.
- Max 1,500 discovery slots and 300 history slots if all 30 days and batches fill; not a forecast of usable candidates or sales. Deduplicate and prioritize history for unclassified or inadequately evidenced results. Use verified Amazon UK category identifiers, not fixtures.
- Request at least 400 days of price/rank history where available; require genuine 12-month coverage and seasonal/rank/price stability assessment. Rank is a proxy, not verified sales units. Withhold where required fields or coverage are absent.
- Keepa's published base rates: finder 10 + 1 per 100 ASINs; product request 1 per ASIN with optional costs. Validate exact parameters and costs against current endpoint docs before activation. Sources: https://keepa.com/api-docs/plans-tokens.html and https://keepa.com/api-docs/request-basics.html. Positive balance alone is insufficient to guarantee no overrun.
- One paid API subscription only if later approved. Verify actual checkout total including tax, cancellation date, API entitlement, terms for storage/derived outputs and retention after cancellation. No additional subscription, renewal authorization, orders, supplier outreach or inventory spend. An app stop does not cancel vendor billing.

## Required implementation before subscription
1. Implement documented HTTPS-only Keepa transport with narrowly allowed endpoints/parameters, bounded time and response size, no redirects or automatic retries, secret redaction, strict schemas and token accounting; test with mocks, never actual calls during preparation. Verify the provider's cost-changing options and category identifiers.
2. Enforce daily and cumulative caps, date window, one request per kind per day, sufficient vendor balance and duplicate protection in **one atomic claim transaction** in the production-grade ledger. Reconcile actual tokens and block all further requests on uncertain, malformed, missing-cost or overrun responses. No bypass via alternate workflows. The new offline evaluator is a reference for these checks, not a substitute for atomic enforcement.
3. Build genuine live provenance/normalization and restricted ingestion separate from fixtures. Enforce provider retention/derived-use entitlement; quarantine incomplete or ambiguous data. Test grants, credentials and recovery without secret disclosure.
4. Integrate candidate/history pipeline, profit scenarios with all fees, tax, shipping, sourcing and returns evidence; label assumptions, unknowns and non-verified results, and compare resale vs generic vs private-label. No ingestibles. Feedback text and supplier evidence need independent authorized sources; do not assume Keepa includes them.
5. Connect authenticated dashboard and daily/weekly reports; test end-to-end using mocked data with clear synthetic labels. Confirm external scheduler and notification reliability. Confirm hard stop, no spending after expiry and cancellation procedure.
6. Obtain explicit owner approval of actual price, dates and terms before subscription. Then separate activation approval before any API use, a single supervised probe, reconciliation, and only then automatic capped research.

## Pilot acceptance and deliverables
- Daily: discovered/deduplicated ASINs, history count and coverage, quality holds, provider/ledger usage, skipped requests, no unexpected spend.
- Weekly: sustained demand shortlist, net margin and ROI scenarios with source/confidence, competition, sourcing and risk gaps; no unverified opportunities represented as validated.
- At expiry: final evidence-backed candidate list, coverage and missing data, total calls and tokens, retention status, recommendation whether to stop, extend under separate approval, or investigate a small sourcing sample. No guarantee of profitability. No purchases.
- Reject any live activation until all prerequisites are evidenced. The pilot cannot prove actual profitability without real sales and costs.

## Offline validation
Run from the repository root: `python -m unittest discover -s tests -p test_stage4_pilot_policy.py -v`.
15 tests exercised the proposal, expiry and renewal buffer, input validation, daily and cumulative caps, uncertain outcomes and zero authorization. No network or database access.
