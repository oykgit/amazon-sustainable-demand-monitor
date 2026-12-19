# Stage 5N - Controlled refined UK category validation

## Scope

Stage 5M passed all 423 hosted offline/regression tests. This package wraps
its unchanged three-family plan in a separate, one-time, disarmed live
session ledger. Three fixed UK category-name searches and at most one
dynamic category lookup using complete candidate groups (maximum ten IDs).
Maximum four requests and four documented tokens, with actual cost settled
from the provider response. The provider-side charge is not externally
hard-capped; unknown or unexpected cost blocks further requests.

No product endpoint, historical demand data, product finder, market
research, category registration, supplier decisions or purchases are
enabled. No raw payload, names, ancestor paths, credentials or balances
are retained in logs or permanent ledgers. Only three fixed family/status
rows and provisional matched category/parent IDs are saved privately.
No match is an acceptable accounting-complete review outcome, not proof
of category suitability or commercial viability.

All old 5D/E, 5G, 5I, 5K and 5L ledgers remain intact. 5L must be COMPLETE
with all six accepted one-token attempts, its evidence deadline elapsed,
a real purge after expiry and zero remaining old evidence rows. As
observed at 18:13 GMT on 19 December, 5L had five expired physical rows
and zero visible rows; the scheduled purge had not run since 16:34 GMT.
Run the existing 5L private recovery retention purge; keep all retention
flags true and verify actual deletion. Scheduled GitHub runs may be delayed
or skipped. Expiry-aware access is not physical removal. Backup/PITR
retention is separate, and must be reconfirmed before paid use.

## GitHub installation (offline acceptance only)

Add the eight new files to the main branch:

- stage5n_category_validation.py
- tests/test_stage5n_category_validation.py
- tests/test_stage5n_postgres.py
- sql/stage5n_category_validation.sql
- .github/workflows/stage5n-offline.yml
- .github/workflows/stage5n-controlled-validation.yml
- .github/workflows/stage5n-retention.yml
- STAGE5N_CATEGORY_VALIDATION.md

No existing source files need replacing. Set new repository variables
STAGE5N_DISCOVERY_ENABLED=false and STAGE5N_RETENTION_ENABLED=false.
Keep STAGE5L_DISCOVERY_ENABLED, STAGE5K_DISCOVERY_ENABLED,
STAGE5I_BATCH_ENABLED, STAGE5G_ROOT_ENABLED and STAGE5E_CATEGORY_ENABLED
false. Keep STAGE5L_RETENTION_ENABLED, STAGE5K_RETENTION_ENABLED and
STAGE5E_RETENTION_ENABLED true. No new secrets.

Run **Stage 5N - Refined category validation offline acceptance** on main.
The regression job expects 370 tests (357 mock/offline and 13 disposable
5E Postgres), and the postgres job 122 (12 5G, 20 5I, 21 5K, 30 5L,
39 new 5N). Total expected 492. Download stage5n-regression-evidence
and stage5n-postgres-evidence. Expected:
OFFLINE_LIVE_VALIDATION_READY_NOT_AUTHORIZED.
357 mock/offline tests passed locally. PostgreSQL integration tests were
not run locally; the hosted tests must pass before production migration.

## Later controlled activation (NOT authorized yet)

1. After hosted acceptance request separate permission to install disarmed
   SQL on Neon. Validate exact migration on a disposable branch before
   production and verify effective grants and historical accounting.
2. Enable STAGE5N_RETENTION_ENABLED=true, run **Stage 5N - Private validation
   retention purge**, expected STAGE5N_RETENTION_CHECKED.
   Also refresh 5E, 5K and 5L purges, expected
   PRIVATE_RETENTION_CHECKED, NATIVE_DISCOVERY_RETENTION_CHECKED, and
   STAGE5L_RETENTION_CHECKED. All four purge timestamps must cover the
   entire activation window plus one minute; no old private evidence
   may remain.
3. Reconfirm current applicable terms, internal processing/retention rights,
   backup limits, subscription/renewal, token balance >=4 and explicit
   authorization for one new Stage 5N session of up to four Keepa requests.
   Owner may arm once with expiry at most 15 minutes away (recommend 12),
   and evidence_until at least a minute after expiry, at most two hours
   from current time and a day before renewal. No arming SQL included.
   Verify ARMED and policy_ready=true before enabling live flag.
4. Set STAGE5N_DISCOVERY_ENABLED=true and manually run on main
   **Stage 5N - Controlled refined category validation**, approval
   AUTHORIZE_ONE_STAGE5N_UP_TO_FOUR_KEEPA_REQUESTS.
   The workflow preflights all four retention purges, verifies exact
   output markers before making any paid request, requires five minutes
   remaining before claim, stops dispatch 90 seconds before expiry and
   reserves the last minute for settlement. No automatic retries or
   replay. Network timeouts are bounded but not a strict OS interrupt.
5. On every outcome set STAGE5N_DISCOVERY_ENABLED=false; leave all
   retention flags true. Live success marker:
   PRIVATE_CATEGORY_VALIDATION_EVIDENCE_READY_REVIEW_REQUIRED.
   Read only expiry-aware stage5n.read_private_evidence() as owner before
   expiry. Preserve accounting; do not copy private IDs to public logs
   or automatically register categories. No valid structural match means
   no category-based product pilot; review the strategy before more
   provider requests.
6. Verify real physical purge after expiry. Logical expiry is immediate;
   physical deletion depends on actual scheduled or manual execution.
   A future product pilot will require confirmed evidence, a lawful
   retention/handoff design, product-level non-ingestion and risk
   screening, a bounded cost model and separate authorization.

## Known limitations

Only synthetic category results are available in the offline package.
An accepted live response can still have no unambiguous in-scope category.
The refined policy retains exact parent/root labels and does not infer a
different root from the Stage 5L mismatch. Successful settlement does not
prove independent root corroboration, product safety, sustained demand,
profitability or competition. No live result or number of matches is
promised. The late Stage 5L scheduled deletion must be investigated before
unattended commercial operation; the new live gate refuses stale or
unpurged prior evidence and is not a permanent scheduler repair.
