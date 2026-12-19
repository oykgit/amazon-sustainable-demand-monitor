# Stage 5J — Provider-native UK category discovery (offline)

Add the four files at their exact paths to main. Replace no existing files.

- stage5j_category_discovery.py
- tests/test_stage5j_category_discovery.py
- .github/workflows/stage5j-offline.yml
- STAGE5J_NATIVE_DISCOVERY.md

Keep STAGE5I_BATCH_ENABLED=false, STAGE5G_ROOT_ENABLED=false,
STAGE5E_CATEGORY_ENABLED=false, STAGE5E_RETENTION_ENABLED=true.
Do not reset or rerun any spent ledger. No new schema, variables, or secrets.

Run **Stage 5J - Native category discovery offline acceptance** manually
on main. Expected 279 regression tests (266 mocked/offline + 13 existing
PostgreSQL) and 32 further PostgreSQL tests, total 311. Download
stage5j-regression-evidence and stage5j-postgres-evidence.
Expected marker: OFFLINE_NATIVE_DISCOVERY_READY_LIVE_NOT_AUTHORIZED.
Local mocked/offline: 266 passed, including 40 new tests. The 45 remaining
database integration tests must run on GitHub (not run locally).

## Change of strategy

Stage 5I returned MISSING_REQUESTED_CATEGORY; it consumed one reported token
and settled BLOCKED. The exact missing IDs cannot be recovered because no
raw data was retained. No guessed public category ID is used by this stage.

The provider-native request plan is five UK category-name searches, one per
existing policy family, followed by at most one lookup of up to ten
discovered IDs with parent trees. There is no root-list request.

| Internal family | Search term | Exact proposed leaf labels | Expected immediate parent label |
|---|---|---|---|
| cleaning_brush | brushes | Brushes; Cleaning Brushes | Cleaning Tools |
| drawer_organiser | drawer organisers | Drawer Organisers; Drawer Organizers | Clothing & Wardrobe Storage |
| storage_basket | baskets | Baskets; Storage Baskets | Baskets & Bins |
| nonfood_storage_box | storage boxes | Storage Boxes & Chests; Storage Boxes | Baskets & Bins |
| wardrobe_divider | shelf dividers | Shelf Dividers; Wardrobe Dividers | Clothing & Wardrobe Storage |

Terms and label aliases are proposed internal policy, not provider-confirmed.
Search endpoint /search with domain=2 and type=category. One token per search;
the optional follow-up /category (domain=2, parents=1) costs one token for
up to ten IDs. Planned maximum six requests/six documented tokens. No request
is authorized by this package. The future live system must separately reserve
every dispatch, check current balance, halt on uncertain transport/cost or
policy failure, and avoid retries.

## Safety and evidence

- Reject invalid envelopes, wrong markets, costs, malformed identity, blank
  placeholders and conflicting IDs. Preserve 5B ingestion/exclusion rules.
- Match only explicit named policy candidates with leaf/browse status. Hold
  full (50-result) search pages for possible truncation. Hold families with
  more than two eligible matches; up to two per family, total ten.
- Derive lookup IDs from search results only. Compare the search and lookup
  identity, exact label and immediate parent; validate reciprocal links,
  ancestor browse flags, safety terms, complete paths, cycle/depth limits,
  the existing exact root labels, and no known conflicting ancestor IDs.
- Missing individual lookup records do not invalidate unrelated complete
  paths. A malformed shared envelope or unrequested/overlapping category map
  holds all selected families. If one of two candidates is structurally good
  and the other unambiguously violates policy, the good candidate may be
  provisionally selected. Missing or inconsistent alternatives remain held.
- The in-memory plan and selection hold minimal candidate identity only.
  The exported report contains fixed family/status codes and counts, never
  private names, IDs, trees, raw responses, balances, keys or exceptions.
- No live transport, database writes, registry registration or commercial
  research. The fixtures use entirely invented IDs and topology. A category
  match is not proof of a product's non-ingestible status. Product-level
  screening and separately reviewed retention/rights remain mandatory.
- The prior root allowlist remains unverified. If real labels/hierarchy
  differ or search results saturate, the system holds rather than guessing.

## Subsequent commissioning

After hosted acceptance, implement a separately authorized, non-replayable
discovery session, with at most five fixed searches plus one dynamic batch.
Keep the IDs in memory while the session is running. Before any real data
collection or evidence storage, review the provider terms and retention
policy and design minimal private, expiring evidence and deletion checks.
Do not persist candidate IDs to GitHub logs/artifacts or durable registries.
A match must not automatically enable product research or purchases. No
request can be consumed using a previously exhausted ledger.

Official documentation reviewed:
https://keepa.com/api-docs/category-search.html
https://keepa.com/api-docs/category-lookup.html
