# Stage 5I — Controlled UK category verification

## Installation and offline acceptance

Add these seven files at their exact paths on main. Replace no existing files.

- stage5i_category_verification.py
- tests/test_stage5i_category_verification.py
- tests/test_stage5i_postgres.py
- sql/stage5i_batch_verification.sql
- .github/workflows/stage5i-offline.yml
- .github/workflows/stage5i-controlled-batch.yml
- STAGE5I_CATEGORY_VERIFICATION.md

Set STAGE5I_BATCH_ENABLED=false. Keep STAGE5G_ROOT_ENABLED=false,
STAGE5E_CATEGORY_ENABLED=false and STAGE5E_RETENTION_ENABLED=true.
Do not reset or rerun prior attempts. Do not install the new SQL in production yet.

Run **Stage 5I - Category verification offline acceptance** manually on main.
The regression job expects 239 tests (226 mocked/offline + 13 existing 5E
PostgreSQL); the postgres job expects 32 tests (12 existing 5G + 20 new 5I).
Total 271 tests. Download stage5i-regression-evidence and
stage5i-postgres-evidence. Expected:
OFFLINE_BATCH_DIAGNOSTIC_READY_NOT_AUTHORIZED.
Local mock/offline acceptance: 226 passed; the 45 database integration tests
must be accepted on GitHub (no local PostgreSQL available). No production
credentials or paid provider calls are used by the offline workflow.

## Single request contract

Keepa category lookup supports up to ten IDs in one one-token request.
UK domain 2, category=405254031,3313458031,3028517031,3313450031,3313472031
and parents=1. These are the five public third-party leads from Stage 5C,
not previously verified categories. No root-list request, retry, redirects,
product requests, searches, purchases or other endpoints.

For every requested category, check the exact ID, UK domain, expected name,
expected immediate parent, standard browse flag and leaf status. Require
all candidates, no unexpected or overlapping maps, complete reciprocal
parent-child links, known immediate parent labels, no conflicting ancestry,
no cycles, bounded depth, and an actual root with one of the previously
approved expected labels (Home & Kitchen or Kitchen & Home). Reject extra
unused ancestors. A missing/mismatched label or tree remains blocked, even
if the real provider taxonomy differs. No new root aliases are assumed.
Report only a fixed first failure code, e.g. MISSING_REQUESTED_CATEGORY,
NODE_LABEL_MISMATCH, MISSING_ANCESTOR, ROOT_LABEL_MISMATCH, or
PARENT_CHILD_LINK_MISMATCH. The exact cause of the historical 5G failure
remains unknown. Zero post-request balance is acceptable for this root-free
single-request diagnosis, never authority to send a second request.

A match yields BATCH_DIAGNOSTIC_ACCOUNTED_REVIEW_REQUIRED and the restricted
owner ledger reason BATCH_CHAIN_MATCH_REVIEW_ONLY. This indicates internal
consistency with all five pre-existing leads, not independent root-list
corroboration, category registration, or authorization for research.
No raw provider content, actual names/IDs/ancestor paths, response hash,
balance, secret, or exception text is persisted or printed. Only the fixed
outcome, timestamps and bounded provider-reported token cost are recorded.
If cost cannot be established, leave NULL; this does not imply zero.
The one-token cost is documented by the vendor, not an externally enforced
hard cap. Time limits are checked around blocking network operations but
cannot guarantee a strict OS interrupt during DNS/read. No retries.

## Later owner activation — not authorized by offline acceptance

1. After hosted acceptance, request explicit approval to install the new
   DISARMED-only schema with the same trusted owner as Stage 5D/E/G. Verify
   the actual role grants, prior blocked rows, private evidence count and
   the singleton default. This package provides no production arming SQL.
2. Confirm current terms/rights to use the provider, renewal date/time,
   remaining tokens >=1, cost review, fresh Stage 5E retention purge and
   explicit owner authorization for exactly one additional batch diagnostic.
   The 5G authorization is spent; the new singleton must not reset it.
   The gate requires 5G BLOCKED/INVALID_ROOT_RESPONSE/actual=1 with recorded
   dispatch and settlement, and the original 5D blocked/unknown-cost record.
3. Separately arm the owner singleton stage5i.batch_verification with a
   fresh expiry <=1 hour and at least one day before renewal. Only after
   owner verifies ARMED and ready, set STAGE5I_BATCH_ENABLED=true.
   Existing 5G and 5E flags must stay false; retention true.
4. Only then manually run **Stage 5I - Controlled single category batch
   diagnostic**, main branch, approval AUTHORIZE_ONE_KEEPA_BATCH_DIAGNOSTIC.
   It reuses existing restricted secrets STAGE5D_LEDGER_URL and
   STAGE5D_KEEPA_API_KEY. Never share credentials. Independent committed
   claim and dispatch gates run before a request. One dispatch only.
5. Disable STAGE5I_BATCH_ENABLED after any outcome. Do not rerun or reset
   any uncertain or exhausted attempt. Owner privately verifies ledger
   state/reason/actual/timestamps. A match still requires separate
   evidence/rights review before enabling category or product research.

The trusted code, database owner and ingestion role remain security-critical;
do not hand the role to arbitrary clients. The migration is not idempotent
by design to prevent accidentally clearing an exhausted singleton.

Official provider documentation reviewed:
https://keepa.com/api-docs/category-lookup.html
https://keepa.com/api-docs/category-object.html
