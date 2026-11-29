# Phase 4.0F — Initial offline scheduling and persistent queue

Add the four files in this patch to main. Run the workflow **Phase 4.0F Discovery Scheduling and Prioritization Tests**. Download `phase40f-scheduler-evidence` from the run Summary. It contains the cumulative JUnit report and synthetic queue demonstration JSON. The workflow retains the Phase 4.0E explicit regression list and requires at least 1,284 distinct successful test cases, no skips. It also schedules a synthetic rehearsal daily at 08:31 UTC (GitHub may delay scheduled jobs).

## Scope

`phase40f_scheduler.py` consumes the nine synthetic assessments from the current `phase40e_enrichment.report()` and persists identity, review/rejection state, due time, retry attempts, lease and audit events in SQLite. It is not a production migration, provider collector or payment authorization. Its CLI creates a temporary SQLite database, closes and reopens it twice and deletes it on exit. The two simulated days use fixed dates. Each hosted workflow starts from scratch. No credentials or Render changes are needed.

Identity is SHA-256 over market, engine, ASIN or design hash and source reference. Identical keys are ignored on reinsertion; new evidence does not automatically override an existing decision. This is opportunity deduplication rather than product-wide request coalescing. A failed batch rolls back atomically. Only current review/rejected enrichment statuses and strictly typed disabled safety flags are accepted. This validates scope/flags, not provenance or authenticity.

Review entries are due after seven days; financial rejections after thirty days. High/medium/low intervals are reserved for later verified prioritization and are not assigned by this version. Oldest due time wins, then review before rejected, then deterministic ID. A claim reserves one simulated research unit and a 15-minute default lease. Daily usage and lease state are transactionally stored. The daily limit is supplied by the caller, defaults to 20, and is not a real provider quota or spend budget. Expired claims consume their original allowance; failed tasks retry after 15 and 30 minutes and pause after three attempts. Permanent conflicts pause. Late or duplicate completions and backwards clock updates are refused. Completion statuses are simulated in the demonstration, not fresh provider results. Event history is local only.

## Remaining mandatory gates

Phase 4.0E completion is still required: FBA/FBM comparison, product-specific competition, complete financial integration, provenance validation. Phase 4.0F still needs an approved persistent Neon schema and isolated PostgreSQL integration tests, cross-host worker coordination, provider-specific rate/cost budgets, genuine evidence refresh and age validation, event-driven reactivation, verified high/medium/low scoring and retention controls. No production table is created, no provider is contacted, no purchases or verified opportunities are authorized. `database_writes=0` refers to production databases; local SQLite writes occur intentionally. `neon_writes=0` is explicit.

## Local tests

`python -m pytest -q tests/test_phase40f_scheduler.py`

`python phase40f_scheduler.py`

Expected: nine initial inserts, nine duplicate suppressions, zero early claims, five first-day claims, zero extra claims under a five-unit daily cap, five next-day claims including a retry, nine final records. No real-time market evidence is represented.
