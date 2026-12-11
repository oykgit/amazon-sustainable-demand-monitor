# Phase 4.3H — Operational Resilience and Reporting

## Scope and installation

Derived from the archived Phase 4.2 scheduler repair, secure email worker and Phase 4.3A–G packages. The live main branch was not retrieved. No new schema, credentials or subscription. No marketplace collection or purchases. Existing report identities, transactional five-check daily budget and delivery states remain unchanged.

**Stage 1:** Add these four files in main, one by one:
- `phase43h_operations.py`
- `tests/test_phase43h_operations.py`
- `.github/workflows/phase43h-operations.yml`
- `PHASE43H_OPERATIONS_README.md`

Then replace `phase42_permanent.py` in main with the included version, after checking it against the current main version if it has been independently edited. This is a narrow compatibility change: optional new formatting is off unless `PHASE43H_REPORTING_ENABLED=true` is supplied by the operational workflow; the existing Render dashboard gains a SELECT-only health panel under the existing dashboard flag. No historical body or claim is changed. Do NOT replace the operational workflow yet.

Run **Phase 4.3H Operational Resilience and Reporting Tests** manually on main. The selected cumulative suite must have at least 2504 unique successful tests, no failures or skips. Download `phase43h-operations-evidence.zip`. Its fixture summary is offline, not live research. The workflow supplies only disposable PostgreSQL credentials; production secrets are blank.

**Stage 2 (only after hosted evidence review):** Compare and replace `.github/workflows/phase42-permanent-run.yml` with the staged replacement. It preserves the existing workflow name, concurrency group, storage/delivery gates, ingestion secret and authenticated Render trigger, with direct GitHub Brevo delivery still off. The new env flag is set in the workflow, not a repository variable. Three UTC schedule opportunities (09:10, 13:37, 19:23) share the same daily budget and report identities. These are best-effort GitHub schedules, not guaranteed execution times. Additional runs consume Actions minutes; review account allowance. GitHub may delay/drop scheduled runs. Do not manually backdate observations. No changes to Render settings or Neon roles are needed.

## Recovery rules

The existing worker's `/deliver` call runs Brevo preflight before claiming pending email. The new client retries only when HTTP 503 / PREFLIGHT_FAILED explicitly reports `email_sent:false` and an eligible transient HTTP 429/500/502/503/504 response, with 30 and 60 second waits, maximum 3 attempts. All other failures stop the invocation. In particular network ambiguity, invalid credentials, unknown responses, CLAIMED and UNCONFIRMED never trigger an automatic resend. The existing worker selects only PENDING rows. Each call processes at most three rows; remaining pending rows can be processed at a later scheduled run. No automatic reset of uncertain records. A successful provider acceptance is not proof of inbox delivery.

## Reporting and health

Readable daily/weekly/system text applies only to newly enqueued report identities once the operational workflow supplies the flag. Existing pending, accepted and uncertain reports keep their original bodies. Weekly totals are decision occurrences, not distinct products; observed/missing dates are explicit. Health uses existing SELECT privileges and a bounded 14-day window starting no earlier than the first stored snapshot; today is not treated as a missed completed day. No-history and missing budgets are unknown, not fabricated. The panel displays ledger state counts, missing dates, overdue tasks and daily check allowance. Corrupted snapshot fingerprints fail closed; an unavailable panel does not modify existing stored records.

The offline verification artifact recomputes synthetic fixture summaries for 4.3A–G separately. These are not added to current-day commercial observations or emailed as real opportunities. Live commercial reporting, opportunity/supplier/compliance/replenishment alerts and permanent post-launch data require authenticated provider integration. Existing financial, allocation and live-path gaps remain. Historical uncertain email reconciliation and actual unattended production recovery are not proven by local or hosted offline tests.

## Rollback

Restore the prior `phase42-permanent-run.yml` to stop the additional schedules and enhanced report formatting. Restore prior `phase42_permanent.py` if the health panel has issues. Do not delete database rows, reset email states, or weaken Brevo IP protection. Existing ledger identities and schema remain compatible. The new manual test workflow can remain installed. Node 24-based checkout v5, setup-python v6 and upload-artifact v6 are selected for the new workflow; other historical workflows are not upgraded by this patch.
