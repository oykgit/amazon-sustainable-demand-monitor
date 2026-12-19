# Stage 5G - Controlled single UK root diagnostic

Add these seven files at their exact paths on main. Replace no existing files.
Keep STAGE5G_ROOT_ENABLED absent or false, STAGE5E_CATEGORY_ENABLED=false.
Keep STAGE5E_RETENTION_ENABLED=true until the retained-evidence cleanup is verified.

- stage5g_recovery.py
- tests/test_stage5g_recovery.py
- tests/test_stage5g_postgres.py
- sql/stage5g_root_recovery.sql
- .github/workflows/stage5g-offline.yml
- .github/workflows/stage5g-controlled-root.yml
- STAGE5G_RECOVERY.md

## Offline acceptance FIRST

Run **Stage 5G - Root recovery offline acceptance** manually on main.
The regression job expects 173 tests (154 from 5F, including 13 disposable
PostgreSQL tests, plus 19 new mocked tests). The independent PostgreSQL job
expects 12 additional tests, total 185. Expect
EXISTING_LIVE_RESEARCH_LATCHES_DISARMED and
OFFLINE_ROOT_RECOVERY_READY_NOT_AUTHORIZED.
Download stage5g-regression-evidence and stage5g-postgres-evidence.
No production credentials, real provider requests or production database writes.
The current package has locally verified mock tests; the 25 PostgreSQL tests
must be accepted on GitHub (13 existing, 12 new). No production migration yet.

## Why one root instead of two requests?

Stage 5E blocked before recorded first settlement, so the exact failure and
actual cost remain unknown. Stage 5G isolates the root request only, with one
documented token per request. It does NOT run the five-category batch or approve
a category registry. A full category verification would require a separately
reviewed subsequent stage. The reservation is a software gate, not a provider-
enforced token ceiling. Disabled flags and explicit owner authorization are
independently required.

A separate singleton ledger preserves the original Stage 5D/5E record. A
committed reservation precedes TLS; a second atomic transition consumes the
single dispatch permit before an HTTP request. Recheck policy after TLS. A crash
or uncertain result leaves CLAIMED, DISPATCHED or BLOCKED and cannot replay.
The trusted application and database owner remain security-critical; never
reset the singleton. The former attempt remains BLOCKED.

Only fixed diagnostic reason codes and operational timestamps/cost are retained;
no provider bodies, category lists, raw errors, URLs containing keys or balance
data are stored or printed. A successful response may establish an explicit
provider-reported token count in the restricted owner ledger even if structural
validation fails. Non-200 or unparseable responses retain unknown cost. HTTP
failure does not establish zero consumption. Transport timeout is not a strict
absolute OS-level deadline for DNS or a blocking read; gate before sending and
no retry remain mandatory.

## Later owner activation — DO NOT apply now

After hosted acceptance:
1. Review the original blocked record and any provider-side request history.
   Keep the first cost unknown if not independently established. Confirm active
   terms, allowed use, renewal date/time, current balance >=1, and explicit
   approval of exactly one additional diagnostic. Do not share an API key.
2. Owner may apply the DISARMED-only SQL migration after explicit permission.
   Independently verify grants, original state, no private evidence and fresh
   Stage 5E retention check. The new owner must be the same trusted owner as
   5D/5E. No activation SQL included in this package.
3. Separately authorize the new ledger, with <=1 hour expiry and before renewal
   minus one day. Original Stage 5E flag must remain false and retention true.
4. Only after owner confirms ARMED and ready, enable STAGE5G_ROOT_ENABLED and
   manually run **Stage 5G - Controlled single root diagnostic**, main branch,
   approval AUTHORIZE_ONE_KEEPA_ROOT_DIAGNOSTIC. One dispatch only. Never rerun
   an uncertain or settled case. Disable flag immediately after outcome.
5. Owner privately reads state, reason, actual and timestamps from
   stage5g.root_recovery. Success is ROOT_DIAGNOSTIC_ACCOUNTED_REVIEW_REQUIRED,
   not category registry approval. No category evidence, commercial research,
   purchases, or independent automated provider access.

Contract references (same root endpoint reviewed in 5F):
https://keepa.com/api-docs/category-lookup.html
https://keepa.com/api-docs/request-basics.html
