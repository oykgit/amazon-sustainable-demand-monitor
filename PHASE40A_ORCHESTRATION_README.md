# Phase 4.0A — Unified Discovery Architecture and Orchestration

This is an offline integration rehearsal, not a live discovery system. Four new files; no replacements, dashboard edits, credentials, database migrations, or paid calls.

## Install
Add individually to main: `phase40a_orchestration.py`, `tests/test_phase40a_orchestration.py`, `.github/workflows/phase40a-orchestration.yml`, and this README. Prerequisite: the corrected Phase 3.4H fee repair and the seven historical evidence ZIPs already installed.

Run **Phase 4.0A Unified Discovery Architecture and Orchestration Tests** in GitHub Actions. The explicit test list extends the corrected 3.4H workflow by one module. Expected: 1087 unique successful cases (1046 earlier + 41 new), no skips. Artifact: `phase40a-orchestration-evidence.zip` with `phase40a-tests.xml` and `phase40a_report.json`. A failed run may have incomplete artifacts.

## Architecture
`route` plans discovery/catalogue/offers/history through the existing Phase 3.1A capability contract, one route per market and commercial engine. A deterministic SHA256 routing key includes market, currency, engine, provider, destination, fixture date and budget policy. It is an in-memory routing identifier, not persisted deduplication, a scheduler, or a portfolio allocation. All non-synthetic providers are blocked before financial execution regardless of credentials. Unknown inputs raise errors.

`execute` uses the existing 3.4C artificial input fixture and creates 24 months of artificial history for the same reference ASIN. It executes 3.2F historical risk assessment, 3.3G competition and sourcing assessment, 3.4D metrics, 3.4E stress, 3.4F capital and 3.4G financial scoring. `merge` joins by scoped reference ASIN, market, currency, engine, supplier, offer and fulfilment method. It rejects duplicate or missing financial identities, mismatched currency/marketplace/budget, unsafe flags and unknown decisions. Earlier rejections take priority. There are no purchase recommendations or eligible candidates in this phase; all otherwise non-rejected cases remain Review because historical conservative pricing is not yet linked to the financial selling-price scenario. FBA launch uses an existing synthetic reference listing, not a verified new manufactured product.

Default budget is EUR750, 20% reserve, EUR600 available per independent hypothetical assessment; configurable whole-euro EUR500–1000 and integer reserve 0–50%. These are not simultaneous allocations. UK calculations use GBP with upstream fixture FX. Destination is Amazon only for both engines in this phase; eBay is not treated as an Amazon demand proxy, and actual eBay sourcing discovery and matching are not executed here. The corrected eBay fee logic remains in the selected regression suite.

The report executes four synthetic routes, each six supplier offers x two fulfilment methods (48 assessments), and records 16 blocked non-synthetic provider routes. Expected default results: 40 Rejected, 8 Review. All provider, demand, supplier, fee, cash-flow and scoring evidence is synthetic; no verified market opportunities. No production authorization. No network calls, database writes, schedules or purchases are implemented. The socket/DNS guard is a test of ordinary Python networking, not a process-level sandbox.

## Local verification
41 new tests passed; the cumulative run timed out before completion. Collection confirmed 1087 distinct test identities in the explicit suite. Streamlit unavailable locally, so hosted full regression remains mandatory. The workflow retains earlier Phase 3.4H archived-audit tests; it does not regenerate the seven full Phase 3.4H fresh reports on each 4.0A run. Next stages must implement actual candidate discovery, source authorization, keyword/niche input contracts, evidence enrichment, price consistency, persistent deduplication, scheduling and reporting.
