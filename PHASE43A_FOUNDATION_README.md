# Phase 4.3A — Architecture and Eligibility Foundation

## Installation (additive, no replacements)

Add exactly these files to the main branch, preserving the directories:

- `phase43a_foundation.py`
- `tests/test_phase43a_foundation.py`
- `.github/workflows/phase43a-foundation.yml`
- `PHASE43A_FOUNDATION_README.md`

Run **Phase 4.3A Architecture and Eligibility Tests** manually in GitHub Actions. No new secrets, repository variables, database migrations, paid provider accounts or Render changes are needed. Do not change the existing production-facing deployment, synthetic operations schedule, email ledger, or database roles.

## Design and source compatibility

This package is based on the uploaded repository archive `amazon-sustainable-demand-monitor-main(10).zip`, with the subsequently supplied Phase 4.0F–4.2 packages applied locally, including the Phase 4.2 scheduler repair. The current live GitHub HEAD was not retrieved. The new module imports the existing `phase40a_orchestration` and `phase41_recommendations` interfaces and does not change them. The legacy report is evaluated in a separate offline compatibility adapter: nine rejected legacy fixture opportunities remain rejected in their original report and are additionally withheld from the expanded system pending eligibility evidence. A legacy launch design is a possible generic/private-label candidate, not an already qualified commercial strategy. A reference ASIN cannot establish eligibility for a different proposed product.

## Implemented offline contracts

- Irish business establishment/management, provisional sole-trader structure, EUR reporting currency, €500–€1,000 budget, owner purchasing authority. The default illustrative budget is €750 and reserve 20%, preserving the earlier default. The reserve is configurable within the existing offline policy range.
- UK and IE offline research scopes; US, DE, FR, ES and IT remain disabled. Separate sales market, supplier country, inventory country and business establishment. Two-letter supplier/inventory country codes are format-checked only. Market settings are optional reference strings, not validated tax rules, marketplace IDs, fee tables, exchange rates or provider permissions.
- Three independent commercial strategies; FBA/FBM are independent fulfilment methods. Reject and defer are outcome definitions. Actual strategy ranking is Phase 4.3B; no commercial decision is made here.
- A common structured eligibility gate for discovery, supplier matching, ranking, profitability, purchase recommendations and replenishment. All listed ingestible categories, or an explicit ingestion flag, are excluded even when another structured claim says the product is non-ingestible. Missing, unknown, conflicting, stale, out-of-scope or unverified classifications are withheld. The 30-day fixture freshness threshold is a provisional design choice, not a legal or commercial standard. Non-ingestible food-contact items have an explicit compliance requirement. The exclusion policy is exercised for every configured market, strategy, fulfilment method and stage.
- Evidence classifications include verified, provider-reported, calculated, estimated, assumption, synthetic, missing and outdated. The classification label is not proof of authenticity; all non-synthetic positive claims are withheld by this offline implementation. No inference from product titles. No authenticated real-world classifier or data collection is present. Synthetic non-ingestible cases can enter offline analysis only; every commercial recommendation and purchase remains blocked, even for apparently eligible cases.
- No network, paid calls, persistent writes, purchases, supplier outreach, provider activation or changes to the operational email system.

## Validation and limits

Local new tests: 349 passed. Focused combined regression (foundation, Phase 4.1/4.2 operations, permanent storage, Render delivery and Brevo tests): 441 passed, 2 skipped, 4 subtests passed. The two PostgreSQL tests require a disposable local PostgreSQL service; no live Neon database was used. Full hosted regression remains required. The new manually dispatched workflow reuses the Phase 4.2 selected cumulative suite, adds the 349 new cases and Render/Brevo cases, uses disposable PostgreSQL and requires at least 1,838 unique successful JUnit cases with no skipped, failed or errored cases. This floor is based on the prior verified 1,463 hosted tests plus the added cases; hosted results may differ and must be inspected. It uploads JUnit and offline JSON evidence. Existing workflow dependencies are preserved in this isolated test workflow; dependency modernization remains Phase 4.3H/I work.

`python phase43a_foundation.py` produces a deterministic synthetic report with 54 demonstration combinations (12 eligible for offline analysis only, 6 future-market blocked, 18 excluded, 18 withheld) and compatibility results for the 9 legacy opportunities. No production-ready or verified opportunity claims are made.

## Important integration boundary

The new gate is implemented and tested as a shared contract, with a legacy compatibility adapter. It is not yet wired into every old discovery/supplier/recommendation entry point or the deployed dashboard and scheduler. Those pre-existing paths remain synthetic-only and unchanged. Before activating any live commercial path, it must be made to use the mandatory eligibility gate and an authenticated classification source; test that no bypass exists. Ingestible exclusion in the real marketplace cannot be guaranteed by this offline fixture taxonomy alone. Complete the integration in the subsequent strategy, supplier, finance and reporting subphases, then audit coverage in Phase 4.3I. Until then no live opportunities or final purchasing recommendations are authorized. Do not treat this package as approval to activate providers or new marketplaces.
