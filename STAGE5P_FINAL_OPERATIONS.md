# Stage 5P — Final automation and operational deployment (bounded UK pilot)

## Release status and scope

This patch is the final planned development stage. It adds a **seven-day bounded, unattended UK pilot** on top of the verified Stage 5O live request contract. It does not claim that a profitable product, marketplace-wide competition, Amazon unit sales, supplier sourcing, private-label suitability, or compliance have been verified. Stage 5O retrieved six products; all were on identity/safety hold. The original broad hold code cannot identify which check failed. Stage 5P records granular hold reasons, adds title-order flexibility, and rotates the two selected ASINs per product family through the returned search list, without broadening the ingestible and high-risk exclusion boundaries. No new provider requests occurred in building this patch.

This is a finite initial authorization, not perpetual unattended production. Each UTC day is claimed once, with up to 3 searches (10 tokens each) plus one batch (1 token per ASIN; up to 6). No more than 4 requests or 36 planned tokens per day; no more than 7 daily claims or 252 planned tokens total. An unexpected provider-reported charge is recorded without falsification and stops the entire campaign. Unknown dispatch, a blocked or incomplete prior claim, stale retention, revoked permission or expired authorization prevents subsequent sessions. No automatic replay, reset, forced update, historical backfill or purchase. This is a conservative budget estimate based on documented Keepa pricing, not a provider-side hard limit or actual bill guarantee.

The UK searches stay within the three previously approved pilot families. A maximum of 42 candidate screens across seven sessions does not mean 42 distinct or eligible products. Stage 5P reuses the 365-day proxy (12 blocks with 90% positive history, rank improvement in at least 10 blocks, stable reference or category-specific rank, recent update). Rank and offer count are not sales volume or market-wide competition. Product price is a conservative historical price proxy. The sourcing-cost ceiling assumes 40% selling expenses plus £1 and 20% target contribution; it is not actual fee, VAT, FX, ROI, or profit. Products missing metadata, variants, risk, incompatible history, etc. are held without ASINs. Generic vs private-label choice requires verified supplier/IP/brand/packaging/differentiation evidence; no review scraping or purchasing. Opportunity reports are preliminary review leads only.

Private evidence: up to two hours, no raw provider response persistence, no identifiers on logs or emails, expiry-aware database function accessible only via the restricted monitor reader for the authenticated dashboard. Existing 5O owner-only data access unchanged. An open dashboard must refresh to remove previously rendered rows. Retention cron is best effort; the read function prevents fresh access to expired rows even if the purge is late. Accounting persists (dates, request cost/state, email state). Seven-day email summary contains aggregate operational accounting, no provider product identifiers, prices or histories.

## 1. GitHub installation (no activation)

Extract this ZIP and **replace app.py in main** (the exact previously retrieved app with a new authenticated navigation entry and updated collection caption). Add the other nine files to main, including hidden .github paths:
- stage5p_operations.py
- sql/stage5p_operations.sql
- tests/test_stage5p_operations.py
- tests/test_stage5p_postgres.py
- .github/workflows/stage5p-offline.yml
- .github/workflows/stage5p-discovery.yml
- .github/workflows/stage5p-retention.yml
- .github/workflows/stage5p-email.yml
- STAGE5P_FINAL_OPERATIONS.md

There are ten files total including app.py and this guide. Keep every other file/workflow, including Stage 5O, unchanged. No credential belongs in this public repository. Render's existing Streamlit login and DATABASE_READER_URL are reused; the new navigation page remains unavailable until schema install.

Run GitHub Actions **Stage 5P - Final operational offline acceptance** and return both stage5p-regression-evidence.zip and stage5p-postgres-evidence.zip. The new mocked regression includes 21 tests, the disposable DB suite adds 13 tests. This is not a live workflow. Local mocked tests passed; PostgreSQL execution still needs verification in the hosted CI.

## 2. Install schema after acceptance and explicit owner authorization

SQL file only creates stage5p, disarmed, with a restricted read-only dashboard function, dedicated daily run/attempt/evidence ledger, and separately claimed email ledger. No prior schema changes. Installation is separate from campaign approval. Verify zero reservations and no email claims. Check 5O COMPLETE, all four accepted costs 10+10+10+6, source evidence expiry has elapsed, and physically purged. Do not copy private evidence or reset earlier ledgers.

GitHub Variables before activation:
- STAGE5P_DISCOVERY_ENABLED=false
- STAGE5P_RETENTION_ENABLED=true
- STAGE5P_EMAIL_ENABLED=false
- STAGE5P_APPROVAL (unset until approval)
- STAGE5O_DISCOVERY_ENABLED=false
- STAGE5N_DISCOVERY_ENABLED=false
- STAGE5L_DISCOVERY_ENABLED=false
- STAGE5K_DISCOVERY_ENABLED=false
- STAGE5I_BATCH_ENABLED=false
- STAGE5G_ROOT_ENABLED=false
- STAGE5E_CATEGORY_ENABLED=false
- STAGE5O_RETENTION_ENABLED=true
- STAGE5N_RETENTION_ENABLED=true
- STAGE5L_RETENTION_ENABLED=true
- STAGE5K_RETENTION_ENABLED=true
- STAGE5E_RETENTION_ENABLED=true

Run Stage 5P - Private evidence retention purge; expect STAGE5P_RETENTION_CHECKED. Later run 5O purge once its evidence expires; never trigger 5O live again. Existing prior purge workflows stay on. The 5P discovery workflow refreshes all six purge checks before any paid request; policy independently checks coverage through the request window plus one minute. No user action is needed on routine successful scheduled days.

## 3. Campaign authorization (separate decision)

Only after prior evidence purge, successful test artifacts, dashboard access and current provider terms/balance/renewal confirmation:
- user authorizes up to seven daily sessions, at most 28 requests and 252 planned tokens total
- owner sets policy state ARMED, approved/prior_reviewed/cost_reviewed true, verified terms reference, verified renewal timestamp, balance >=252, starts_at and ends_at (<= seven days, <= renewal minus one day), email_approved separately
- GitHub variable STAGE5P_APPROVAL=AUTHORIZE_STAGE5P_SEVEN_DAYS_252_TOKENS, then STAGE5P_DISCOVERY_ENABLED=true
- use Stage 5P - Bounded daily UK discovery (manual first controlled run or scheduler 08:37 UTC). No approval input on each day; the finite DB policy is the authority. Start only after owner has armed and reviewed exact dates.
- expect STAGE5P_PRIVATE_SCREEN_COMPLETE or CLAIM_BLOCKED (gate prevented new session). No retries after uncertain results. Confirm run accounting privately, check actual dashboard. If blocked/uncertain, disable discovery and investigate within 5P, never reset an attempt. A later day does not bypass a blocked claim. Disable discovery at campaign end. Any new paid campaign requires new explicit approval and an audited bounded mechanism; this schema deliberately does NOT reset/renew or authorize a second campaign automatically.

Dashboard: authenticate with the existing private app login; open Automated UK research (Stage 5P). Shows fresh records for review, accounting and email status. No actual provider requests from a page view. The dashboard needs the existing DATABASE_READER_URL with monitor_reader, not a DB owner password. Verify that app access and reader rights are restricted before enabling production campaign.

## 4. Email delivery (independent opt-in)

Use existing Brevo send_report implementation over HTTPS directly from the dedicated GitHub workflow, separate from the previous Render trigger that returned ambiguous status. This does not retry or reconcile any legacy Phase 4.3H emails. It requires the user to confirm the same verified Brevo key and sender are authorized for this new workflow. If GitHub secrets are absent, configure them once, securely:
- BREVO_API_KEY
- BREVO_SENDER_EMAIL
- REPORT_RECIPIENT_EMAIL = smartproductmonitor@gmail.com

Do not print secrets. Existing Render credentials are NOT automatically copied or inferred. The SQL policy email_approved and GitHub variable STAGE5P_EMAIL_ENABLED must both be true to permit email. One email per UTC day (max seven), Sunday includes rolling seven-day summary, preliminary/system attention reflected in subject. Scheduled 09:12 UTC; manual first run allowed only after explicit approval and can consume that day's permit, so verify after research completes. Report can explicitly say NO_RUN if discovery has not run. Email does not contact Keepa. Claims are committed before sending; unknown/failed email blocks further email claims without reconciliation, and no retry on the same day. Provider ACCEPTED does not confirm inbox receipt.

Manual verification: expect STAGE5P_EMAIL_ACCEPTED; check the dedicated inbox, not just status. On uncertainty, disable email and inspect the ledger. No legacy worker state is changed. Daily operational summary includes current screening counts, and seven-day accounting; actual fresh candidate details only on private dashboard. Commercial alerts remain conditional and no verified recommendations.

## 5. End-of-stage acceptance

The final planned stage is complete only after hosted tests, schema installation, fresh retention, at least one authorized live run and an unattended scheduled run, private dashboard verification, and accepted/received email separately. No verified commercial recommendation until actual cost, fees, tax, safety, IP, supplier and market competition data exist; no automated purchasing. A seven-day pilot is not perpetual operational authorization, and GitHub schedules can be delayed. Final commercial deployment should not be declared proven merely because a workflow returns success. Resolve any issues in 5P, without creating an additional numbered stage.
