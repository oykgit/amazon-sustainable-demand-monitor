# Stage 4B — Keepa transport and expenditure controls
Status: implemented and locally mock-tested, NO LIVE RELEASE.

The Stage 4 draft branch adds two modules, tests, and an isolated PostgreSQL CI workflow.
No production credentials, migrations, deployment, subscription, API calls or orders are involved.
The hard-coded LIVE_RELEASED=False prevents run_live from issuing real calls, irrespective of configuration.

## Request contract
Fixed host api.keepa.com:443, TLS certificate validation, no redirect following or retry.
Request shapes are generated from typed Amazon UK (domain 2) request objects, not arbitrary URLs:
- Finder: one page (50 results), documented category field and £8–£35 price filter, no Search Insights.
- History: maximum ten unique ASINs, 400 days of historical data, update=-1 to avoid paid forced refreshes, no offers/rating/buybox/stock options.
- Gzip (bounded compressed and decompressed bytes), 20-second socket timeout and elapsed checks; a strict absolute DNS/socket deadline still requires verification before production.
- Errors are fixed diagnostic labels, never provider bodies or key-bearing URLs. Validate JSON shape, token accounting and returned ASIN/domain identities. A valid envelope is not validated demand evidence; no raw payload is retained or released to commercial workflows.
- Category IDs used in tests are fictitious. A verified UK category allowlist and non-ingestible classification remain prerequisites to production use.

Primary documentation:
https://keepa.com/api-docs/request-basics.html
https://keepa.com/api-docs/product-finder.html
https://keepa.com/api-docs/product.html
Finder's base charge is described relative to the result set; confirm the exact ceiling for our page size before activation. Do not equate 12 reserved tokens with a vendor-enforced maximum. History base costs and update=-1 are documented; actual expenditure must still be reconciled.

## Durable ledger contract
A single fixed control row and request table; row lock on PostgreSQL, BEGIN IMMEDIATE on disposable SQLite. Both implement one atomic reservation transaction before transport. Production migration and least-privilege grants have NOT been applied. Do not create the schema manually on Neon yet.
Control settings are disarmed until explicit approval, verified costs and retention rights; no app endpoint currently activates them.
- Use DB time (PostgreSQL), UTC dates, 30 days or renewal minus one day, and a 60-second closing margin.
- One Finder and one history request/day, two calls/24 reserved tokens per day, 60 calls/720 reserved tokens in campaign.
- Unique fingerprint across pilot and unique kind/day. No automatic replay. Individual ASIN overlap across different history batch fingerprints must also be prevented by Stage 4C candidate selection.
- Debit 12 before dispatch; settle reported cost and validated remaining balance. The stored balance is not a real-time vendor preflight; a dedicated API key with no parallel external consumers and validated initial balance are required. No modeled token refill; conservative balance exhaustion halts research.
- A CLAIMED row remaining after crash, UNCERTAIN outcome or OVERRUN blocks all further requests. No automatic clearing or refund. A provider may still charge more than expected; block subsequent calls rather than asserting rollback of an external charge.
- Stage 4C must verify production roles, apply audited migration only after authorization, ensure all provider pathways use this same ledger, bind exact approved categories/terms/window, enforce expiry immediately before network dispatch, integrate automatic selection, normalization and legitimate retention separately from simulated data, and verify scheduler/reporting and final cancellation procedure. No live payload storage or pipeline integration is included in Stage 4B.

## Verification
Local Python suite: 44 passing tests (15 Stage 4A + 29 Stage 4B);
one explicit PostgreSQL-only integration test skipped locally because no server is present.
GitHub workflow stage4b-offline.yml uses a dedicated PostgreSQL 16 service and literal loopback-only test connection; no Neon credential is consulted. Await its result before PostgreSQL acceptance. The production integration remains blocked even if the CI test passes.
