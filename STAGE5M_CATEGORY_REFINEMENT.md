# Stage 5M - Offline category discovery refinement

## Decision following Stage 5L

Stage 5L completed all six requests, settled six reported tokens and stored
five private result records. No family passed structural matching.
The Stage 5M starting point is the internal decision codes reviewed by the
owner. No raw provider data, private category identifiers, names, balances,
or expired evidence are copied into this package. The prior ledger remains
unchanged and all retention schedules remain enabled.

| Internal family | Stage 5L obstacle | Proposed next action |
| --- | --- | --- |
| Cleaning brush | Search saturation | Narrow "brushes" to "cleaning brushes" |
| Drawer organiser | Too many exact candidate matches | Retain "drawer organisers"; review the entire bounded candidate group |
| Storage basket | Too many exact candidate matches | Narrow "baskets" to "storage baskets"; review complete group |
| Non-food storage box | Root mismatch | Defer pending separate taxonomy review |
| Wardrobe divider | Root mismatch | Defer pending separate taxonomy review |

Search terms are internal proposals, not verified Keepa taxonomy or a
guarantee that the provider will return matches. The latter two families are
deferred rather than broadening the permitted root labels based on missing
evidence. The goal is to establish a small verified initial research scope,
not force all five families to pass or declare products approved.

## What changes in 5M

- Three planned UK category-name searches and, ONLY if complete groups fit,
  one dynamic lookup (at most ten IDs), four future requests at most.
  The planned documented token reservation is four; provider costs are not
  externally enforceable by the software.
- Existing exact leaf and immediate-parent allowlists, permitted roots,
  strict parsing, domain, ID, exclusion and browse checks remain unchanged.
- Resolve up to five exact candidates per family rather than holding all
  groups with more than two. Saturated responses or groups with more than
  five candidates remain held; never take an arbitrary subset.
- Allocate whole groups in a predeclared order (cleaning, drawer, basket).
  If a group's size exceeds remaining capacity, hold it and consider only
  whole later groups that fit. No cross-family conflicting IDs selected.
- Validate entire linked ancestor paths BEFORE treating a mismatched root,
  parent or other policy exclusion as a disqualification. Incomplete,
  inconsistent, ambiguous or competing valid paths remain held.
- Provisional structural matches are not verified commercial eligibility,
  independent root corroboration, product-level non-ingestion verification,
  or authorization to register a category. No root name is inferred from
  Stage 5L's generic mismatch code.

## GitHub installation (offline only)

Add these four new files to the main branch at their exact paths:

- stage5m_category_refinement.py
- tests/test_stage5m_category_refinement.py
- .github/workflows/stage5m-offline.yml
- STAGE5M_CATEGORY_REFINEMENT.md

No existing files need replacing. No new Neon schema, database migration,
secret or repository variable. Keep every live discovery/category variable
for 5E, 5G, 5I, 5K and 5L false. Keep all existing retention flags true.
Stage 5M has no live CLI mode and no transport/DB execution workflow.

Run **Stage 5M - Category refinement offline acceptance** on main.
The regression job is expected to run 340 tests (327 mock/offline and
13 existing disposable 5E Postgres); the postgres job reruns all 83
existing 5G/5I/5K/5L tests. Total expected: 423 tests.
Download stage5m-regression-evidence and stage5m-postgres-evidence.
Expected marker: OFFLINE_CATEGORY_REFINEMENT_READY_NOT_AUTHORIZED.
Local execution passed 327 mock/offline tests. No local PostgreSQL service
was available; hosted PostgreSQL regression verification remains required.

## Stage 5N handoff

The 5M plan is intentionally not an API caller. A future 5N controlled
adapter needs separate approval, a disarmed one-session ledger, automatic
fresh purge checks with full-window coverage, exact four-request cap,
explicit token accounting, one dynamic batch, no replay/retry, and private
evidence expiry. Prior 5L completion and accounting must be preserved.
No request to a product endpoint is authorized by 5M; an actual product
pilot needs separately confirmed category evidence and its own authorization.
Do not reset or rerun Stage 5L. Review prior private evidence expiry and
deletion through the retention job, not by copying the evidence elsewhere.
No automatic category registration, product eligibility classification,
commercial research, reporting activation or purchases is authorized.

## Limitations

The proposed terms and candidate-path logic were tested on synthetic
fixtures only. They might still produce saturated, empty, ambiguous or
out-of-scope results in the actual UK catalog. Root labels and non-ingestible
product status are not proved by synthetic matches. A complete valid path
is review evidence only, not a basis for purchasing stock.
