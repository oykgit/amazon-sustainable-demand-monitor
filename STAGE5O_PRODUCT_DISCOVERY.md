# Stage 5O — Controlled UK product-first discovery

This is an additive patch to the existing Amazon Sustainable Demand & Reselling Opportunity Monitor main branch. Stage 5N's category validation is not used as a product eligibility requirement. The stage installs disarmed, with no paid requests, no automatic live scheduling, no purchases, no external reporting and no changes to any previous schema.

## Scope and documented cost

Keepa official request documentation:
- https://keepa.com/api-docs/product-search.html
- https://keepa.com/api-docs/product.html
- https://keepa.com/api-docs/product-object.html

Three keyword searches: manual household cleaning brush, drawer organiser, household storage basket. Search in UK domain 2, using `type=product&asins-only=1`; at most two unique ASINs from each ranked response, deduplicated across families. Each search costs 10 tokens. Optional one product batch (up to six ASINs) uses UK domain 2, history=1, days=400, stats=365, update=48. One token per requested product; no offers, ratings, stock or forced refresh options. Total documented maximum: 36 tokens across four requests. If the observed token cost differs or response is uncertain, halt and do not retry. Even an ambiguous dispatch consumes its permit. The authorization is for one session, not recurring calls; a documented budget is not a provider-side hard cap.

## Screening methodology

- Exclude ingestibles and products with obvious food-contact, child, animal, medical, cosmetic, electrical, chemical and other risk markers from title, features and taxonomy; requires positive family match, standard product, explicit non-adult status, no known redirect or variation parent. Conservative indicative safety screen, not proof of regulatory compliance, intellectual-property rights or suitability for private label.
- Require tracking dating back at least 365 days and provider update within three days. Use category-keyed sales rank history or the main rank with a provably stable reference category. Never mix ranks from different categories. Sample trailing 365 days at daily midpoints using the change-only history's last recorded value. Require at least 90% positive rank and new-price observations in all 12 equal-length blocks, and at least one observed rank improvement in at least ten blocks. No inference of actual sales quantities or guaranteed demand. Missing references, rank or history hold the candidate.
- Take the third-lowest block median new price as a conservative price proxy (not guaranteed selling price), within £5–£30. Record the current new-offer count as a listing competition indicator, not category-wide competition or verified seller counts.
- Scenario ceiling: 40% of the proxy selling price minus £1 (illustrative selling expenses 40% of price + £1; target contribution 20% of price). This is not actual Amazon fees, VAT, tax, shipping, sourcing, ROI or profit. No commercial recommendation until actual landed costs, fees, tax, product-market competition and currency conversion are verified. No automatic purchase or sourcing commitment. Generic/private-label decisions remain unverified until differentiation and IP/supplier checks are possible.
- Keep only strictly typed, minimal private evidence for up to two hours. Hold rows carry no product identifier or metrics. No raw provider data in logs, artifacts or email. Expired/revoked evidence is hidden immediately by owner-only read function and removed by scheduled purge; GitHub scheduling delays are possible. Never export provider data from this pilot.

## 1. Upload / run offline acceptance

Extract the ZIP and add all eight files to main preserving paths (including hidden .github). No existing file needs replacement. Run GitHub Actions **Stage 5O - Product discovery offline acceptance** (manual dispatch, main). Both jobs must pass. Download `stage5o-regression-evidence` and `stage5o-postgres-evidence` and submit them for review before schema installation. No production secrets used by offline tests.

## 2. Schema installation (separate approval)

Install `sql/stage5o_product_discovery.sql` once as the existing Neon schema owner, after successful review and explicit authorization. This creates only stage5o; no prior schema changes. Establish that `stage5n.session` is COMPLETE with exactly four accepted one-token attempts, prior evidence reviewed, and expired/purged; preserve the prior ledger. The code requires the actual post-expiry purge and recent purges covering the entire activation window.

Repository variables (before any live authorization):
- STAGE5O_DISCOVERY_ENABLED=false
- STAGE5O_RETENTION_ENABLED=true
- STAGE5N_DISCOVERY_ENABLED=false
- STAGE5L_DISCOVERY_ENABLED=false
- STAGE5K_DISCOVERY_ENABLED=false
- STAGE5I_BATCH_ENABLED=false
- STAGE5G_ROOT_ENABLED=false
- STAGE5E_CATEGORY_ENABLED=false
- STAGE5N_RETENTION_ENABLED=true
- STAGE5L_RETENTION_ENABLED=true
- STAGE5K_RETENTION_ENABLED=true
- STAGE5E_RETENTION_ENABLED=true

Run the new retention workflow plus existing four retention workflows. Successful Stage 5O message: STAGE5O_RETENTION_CHECKED. Do not start paid workflow until terms, subscription renewal, balance >=36, prior evidence and cost review have been attested and fresh purges are confirmed. Ledger owner explicitly arms a fresh one-shot session only after user approval. Approval literal: AUTHORIZE_ONE_STAGE5O_UP_TO_FOUR_REQUESTS_36_TOKENS. The enabled variables and approval input alone cannot arm the DB. Do not reset a claimed, finished or blocked ledger.

## 3. Controlled activation and review

After separate authorization and owner arming, enable only Stage 5O discovery and manually run **Stage 5O - Controlled product discovery** once. It refreshes all five purges before network calls; claim requires at least seven minutes of activation time and all five recent purges covering deadline plus one minute. SQL reserves 36 tokens; dispatch enforces 10/10/10 and optional 1–6. On success stdout is PRIVATE_PRODUCT_SCREEN_EVIDENCE_READY_REVIEW_REQUIRED; this is evidence present for private review, not a confirmed opportunity. A result can contain zero candidate rows and still be a successful bounded session. No retry on uncertainty.

Afterwards disable STAGE5O_DISCOVERY_ENABLED and retain purge flags. Review in Neon SQL as schema owner using `SELECT * FROM stage5o.read_private_evidence();` before expiry; only aggregate counts/status and no ASINs or provider metrics in shared/public logs. Do not paste private candidate details into external tools. The ledger records known/unknown actual charges independently of evidence. Stage 5P remains the final planned automation/operations stage, conditional on verified results and data rights; fixes stay within these stages.

## Test status

Local mocked tests have no provider calls, and disposable PostgreSQL tests are included for GitHub Actions. PostgreSQL execution and real provider response contracts still require confirmation. Do not treat synthetic data as proven live results.
