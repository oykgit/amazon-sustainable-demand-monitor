# Phase 4.0B — Automated Product and Keyword Discovery

Offline contract rehearsal only. No live search, network transport, database writes, paid requests, purchase or commercial recommendation. Requires Phase 4.0A and earlier patches, including the Phase 3.4H fee repair.

## Installation
Add these four files at their exact paths on main:
- `phase40b_discovery.py`
- `tests/test_phase40b_discovery.py`
- `.github/workflows/phase40b-discovery.yml`
- `PHASE40B_DISCOVERY_README.md`

Run **Phase 4.0B Automated Product and Keyword Discovery Tests** in GitHub Actions. Expect 1,126 unique successful tests (1,087 previous + 39 new); the workflow rejects duplicates, skips, failures and errors. It uploads `phase40b-discovery-evidence` containing XML and JSON reports. Local demonstration: `python phase40b_discovery.py`.

## Contract
The fixed synthetic category taxonomy has six seeds across home storage, office and garden. Each seed expands into its base keyword and two modified keywords (compact, reusable). Keyword normalization is ASCII English, whitespace/hyphen normalization, 2–8 distinct meaningful terms. This is rule-based query planning, not measured keyword demand. Relevance requires every meaningful query token in a listing title and the same category; no stemming, semantic ranking, search volume, or actual search results. The engine scans supplied synthetic records in memory; it does not fetch or infer ASINs from text. Input is bounded at 1,000 records per route. Organic records only. Structured catalogue normalization reuses Phase 3.1B, including barcode checks. Duplicate records are removed within each route; ASIN groups stay separate across markets and engines. Conflicting structured attributes or shared GTINs across ASINs quarantine eligible in-scope organic records. Invalid records are excluded, not used as identity evidence. Missing attributes trigger review; no imputation. This is not authenticated identity verification. No raw titles are returned. Synthetic ASINs in the report are fixture identifiers, not real product recommendations.

`ENRICHMENT_QUEUE` is a research status only, not a financial candidate. FBA niches are keyword routes with reference ASINs; multiple keywords may describe the same niche. No manufacturing specification or private-label opportunity is verified. Reselling and FBA routes share the same sample catalogue; no independent demand measurement. Phase 4.0A route/provider and budget policy reused, not full financial execution per discovered product. Phase 4.0C/D/E will connect engine-specific screening and evidence enrichment. Historical price linkage remains outstanding. Persistent deduplication and scheduling are later stages.

## Expected deterministic fixture report
4 executed synthetic routes, 16 blocked provider routes; 18 queries each (72 route instances); 10 input records per route; 5 ASIN groups per route. Totals: 8 enrichment queue, 4 review, 4 irrelevant, 4 identity conflict. Four FBA keyword routes per market (8 total). Counts are route instances, not distinct real products/niches. Each lane excludes one duplicate, one nonorganic record, one malformed ASIN, one wrong-market record. All safety flags false/zero as appropriate. All data synthetic; no production readiness implied.
