# Stage 5H — Root category validation correction (offline)

Add the four files at their exact paths to main. Replace no existing files.
Keep STAGE5G_ROOT_ENABLED=false, STAGE5E_CATEGORY_ENABLED=false and
STAGE5E_RETENTION_ENABLED=true. Do not rerun Stage 5G or reset any ledger.
No new GitHub variables, secrets, Neon migration, or provider authorization.

- stage5h_root_validation.py
- tests/test_stage5h_root_validation.py
- .github/workflows/stage5h-offline.yml
- STAGE5H_ROOT_VALIDATION.md

Run **Stage 5H - Root validation offline acceptance** manually on main.
The regression job expects 200 tests (187 mock/offline and 13 disposable
Stage 5E PostgreSQL tests); the PostgreSQL job expects 12 more, for 212 tests.
Download stage5h-regression-evidence and stage5h-postgres-evidence.
Expected marker: OFFLINE_ROOT_VALIDATION_READY_LIVE_NOT_AUTHORIZED.
Local mock/offline tests: 187 passed. PostgreSQL suites and GitHub workflow
execution must be verified on GitHub; they were not run locally.

## What was corrected

Stage 5G reported BLOCKED_INVALID_ROOT_RESPONSE. That reason is generated
only after successful strict parsing, token/balance checks and validation of
every returned category object's identity, market, parent, name, browse flag
and children. Its old gate combined an empty map, any non-root node, and
absence of an expected browse root in a single rejection. The precise
predicate cannot be reconstructed because no raw response was retained.

Stage 5H splits root-list structure from target suitability:
- ROOT_LIST_EMPTY: no candidate data returned.
- NON_ROOT_NODE_PRESENT: list contains an entry with nonzero parent.
- EXPECTED_ROOT_NAME_ABSENT: no actual root has either existing exact label.
- EXPECTED_ROOT_NOT_BROWSE: an expected root label exists but none is a browse node.
- ROOT_LIST_STRUCTURALLY_VALID: non-empty and all categories have parent zero.
- EXPECTED_ROOT_BROWSE_PRESENT: expected actual root with browse true.
- NO_BALANCE_FOR_FOLLOWUP: zero remaining tokens; relevant only to future calls.

These are fixed codes, not raw names or category IDs. Multiple findings may
coexist. A root-only response can match the structural and target checks with
zero remaining tokens, without passing the old two-request gate. No balance
value is emitted, no extra request is dispatched. Unrelated valid meta roots
are allowed as before; non-root nodes and missing expected roots remain held.
No heuristic label expansion, case normalization, placeholder acceptance or
change to the Stage 5C mapping/ancestor safety rules. Unexpected internal
disagreement fails closed.

The tested root-only result ROOT_CONTRACT_AND_TARGET_MATCH_REVIEW_ONLY is
synthetic, never an authenticated registry approval. Existing Stage 5G code,
ledger and workflow are unmodified. There is deliberately no live mode and
no file input for raw provider data in this CLI. No production database
access, live provider calls, product research or purchases.

## Next decision (not authorized by this package)

After hosted acceptance, review whether a fresh strictly bounded diagnostic
is justified. Keepa supports direct lookup of up to ten specified IDs in a
single request with parent trees. For the five existing UK leads, a future
separately designed parent-tree diagnostic could avoid repeating the global
root-list lookup. It must not be treated as independent root-list
corroboration, must preserve full candidate/ancestor validation and cannot
approve categories from synthetic or public third-party leads alone.
Alternatively a newly authorized root-only diagnostic could use the improved
fixed-code classification. Neither approach may consume a token without
separate owner approval and a fresh non-replayable ledger. Do not retry the
settled Stage 5G authorization. The exact historical cause remains unknown.

Official specification checked 2026-12-19:
https://keepa.com/api-docs/category-lookup.html
https://keepa.com/api-docs/category-object.html
