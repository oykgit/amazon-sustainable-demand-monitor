# Stage 5K — Controlled live provider-native category discovery

Add these eight files at their exact paths to main. Replace no existing files.

- stage5k_live_discovery.py
- tests/test_stage5k_live_discovery.py
- tests/test_stage5k_postgres.py
- sql/stage5k_live_discovery.sql
- .github/workflows/stage5k-offline.yml
- .github/workflows/stage5k-controlled-discovery.yml
- .github/workflows/stage5k-retention.yml
- STAGE5K_LIVE_DISCOVERY.md

Create STAGE5K_DISCOVERY_ENABLED=false and STAGE5K_RETENTION_ENABLED=false.
Keep STAGE5I_BATCH_ENABLED=false, STAGE5G_ROOT_ENABLED=false,
STAGE5E_CATEGORY_ENABLED=false, STAGE5E_RETENTION_ENABLED=true.
Do not install SQL or run live/retention workflows before authorization.

Run **Stage 5K - Live discovery offline acceptance** manually on main.
The regression job expects 304 tests (291 mock/offline + 13 disposable 5E
PostgreSQL); the postgres job expects 53 tests (12 5G + 20 5I + 21 new 5K).
Total 357 tests. Download stage5k-regression-evidence and
stage5k-postgres-evidence. Expected:
OFFLINE_LIVE_DISCOVERY_READY_NOT_AUTHORIZED.
291 tests passed locally; 66 PostgreSQL tests require GitHub acceptance.
No production database change or provider request was performed.

## Live design

The single session reserves up to six documented tokens. Five fixed UK
category-name searches (Stage 5J plan), then at most one dynamic category
lookup of up to ten discovered IDs. No guessed IDs, product requests,
root-list request, retry, redirects, commercial research or orders.
The lookup is skipped when no eligible candidates exist. Stop on unknown
cost, malformed envelope, denied gate, exhaustion of reported balance,
uncertain transport or database settlement. A complete valid category
path may remain provisionally matched when another category is missing.
No additional request after the sixth dispatch. Provider cost is not an
externally enforced hard cap; unusual costs remain unknown/blocked.
TLS connection and read timeouts are bounded but not a strict OS interrupt
during DNS or a blocking read. A committed dispatch permit cannot replay.

Previous 5D/E, 5G and 5I settled attempts are preserved. A new
owner-controlled singleton reserves six, then a committed sequential
dispatch transition and separate accounting settlement gates every request.
The ledger keeps only attempt numbers, times, finite reason codes and
reported cost (NULL if unknown). A failure may leave CLAIMED or BLOCKED
with an unsettled attempt. Never reset, rerun or assume zero cost.

## Private evidence and expiry

The owner's restricted read function stage5k.read_private_evidence() exposes
at most five rows, each with internal family, fixed assessment code and
only provisionally matched category/parent IDs. Unmatched IDs are NULL.
No raw response, names, ancestor paths, balances, URL/key, or provider
statistics are stored or printed. The SQL validates the exact allowed
shape and status/ID combinations and writes evidence atomically with
completion. The trusted database owner and application remain security-
critical; owner has direct table access, so use the expiry-aware read.
No ordinary ingestion or reader role can read the evidence.
A completed session might find zero categories; completion is accounting
and review readiness, not proof of commercially eligible products.
Root labels and exact family labels remain provisional; no unsafe
broadening or automatic category registration occurs.

Evidence expires no later than two hours from collection, and no later
than the explicitly authorized evidence deadline or renewal minus one day.
Expired/revoked material is hidden via the read function. Purge workflow
runs every 15 minutes by requested schedule (GitHub may delay/skip runs).
Verify real purge execution and manually run if needed. Physical deletion
is not guaranteed at the exact logical expiry; backup/PITR retention is
separate. Prior reviewed Keepa API T&C (2026-11-16), §§18(6)-(8), permit
authorized internal processing subject to fees and use restrictions; no
bulk third-party data supply. Owner must reconfirm applicable terms,
rights, current subscription, retention and backup deletion before live
activation. Keep the retention flag true after the session until deletion
is confirmed, even if discovery is disabled.

## Later controlled activation — NOT authorized by offline acceptance

1. After hosted acceptance request separate permission to install disarmed
   schema on Neon. Test on isolated branch and verify owner/grants/prior
   state. The migration is deliberately non-idempotent, not a reset.
2. With schema installed, enable STAGE5K_RETENTION_ENABLED=true and run
   **Stage 5K - Private discovery retention purge**. Expected
   NATIVE_DISCOVERY_RETENTION_CHECKED. Also run Stage 5E purge, expected
   PRIVATE_RETENTION_CHECKED. Both last-purge records must be fresh.
3. Confirm actual token balance >=6, current terms and subscription,
   evidence retention rights, expiry and explicit authorization for one
   session of at most six Keepa discovery requests. Owner may arm once
   with expiry <=1 hour and evidence_until <=2 hours from now, at least
   one day before renewal; both purge stamps must remain fresh.
   No arming SQL in this package.
4. Only after Neon verifies ARMED and policy_ready=true enable
   STAGE5K_DISCOVERY_ENABLED=true. Manual main workflow:
   **Stage 5K - Controlled native category discovery**.
   Approval input: AUTHORIZE_UP_TO_SIX_KEEPA_DISCOVERY_REQUESTS.
5. On any outcome disable STAGE5K_DISCOVERY_ENABLED. Keep retention enabled.
   Success marker PRIVATE_DISCOVERY_EVIDENCE_READY_REVIEW_REQUIRED.
   For both success/failure, review session, attempts and expiry-aware
   evidence privately in Neon; do not paste raw provider evidence into
   GitHub/chat. Audit actual cost, family matches, and evidence deletion.
   No retries, no rearm of spent session, no commercial release.

References: Keepa official Category Search and Category Lookup:
https://keepa.com/api-docs/category-search.html
https://keepa.com/api-docs/category-lookup.html
