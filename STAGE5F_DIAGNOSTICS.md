# Stage 5F — Offline Keepa failure diagnosis and recovery preparation

Add all five files at the exact paths listed below on the main branch. No existing
files are replaced. Keep STAGE5E_CATEGORY_ENABLED=false. Keep the separately
authorized retention workflow enabled until its final cleanup is verified. Do not
rerun Stage 5E verification, reset a blocked claim, or arm another request.

- stage5f_diagnostics.py
- tests/test_stage5f_diagnostics.py
- sql/stage5f_read_only_reconciliation.sql
- .github/workflows/stage5f-offline.yml
- STAGE5F_DIAGNOSTICS.md

Run **Stage 5F - Offline Keepa failure diagnosis** manually from main. Expect 154
tests: 34 (5B), 32 (5C), 33 (5D mock), 15 (5E mock), 13 (disposable 5E PostgreSQL),
27 (5F offline). Local 141 mock tests passed; the existing disposable PG tests
were not executed locally and must pass on GitHub again. The package uses the
existing disposable Stage 5E test DSN, never a production or secret connection.
The workflow is manual-only and has no provider or production credentials.

Expected messages:
- EXISTING_LIVE_RESEARCH_LATCHES_DISARMED
- OFFLINE_DIAGNOSTIC_READY_RECOVERY_NOT_AUTHORIZED

Download **stage5f-diagnostic-evidence** and submit it for review. Artifact presence
alone is not evidence that each test passed.

## Incident and contract review

The observed Stage 5E ledger on 2026-12-19 had state BLOCKED, reservation 2,
first_actual and second_actual NULL, and no private evidence. There was no
confirmed first settlement, so provider consumption is unknown; do not infer
zero cost or assert that HTTP execution occurred. The old singleton cannot
claim again. The current source deliberately emits a fixed failure status, not
exception details. That means the actual underlying cause is undetermined.

The Keepa public documentation, reviewed 2026-12-19, supports the existing UK
root lookup (domain 2, category 0, parents 0) and five-ID parent lookup
(parents 1), one token each. HTTP 402 indicates the key lacks access, 405
indicates a parameter-range error, and 429 indicates token exhaustion; these
are diagnostic possibilities, not findings about the failed run. The API can
report negative remaining balance. The category-object specification also
describes a maximum signed long placeholder for no real category; the existing
validator excludes this placeholder. Stage 5F recognizes it as a review
condition without admitting it to the approved category registry. It is not
evidence that the first request returned that placeholder.

References:
- https://keepa.com/api-docs/category-lookup.html
- https://keepa.com/api-docs/category-object.html
- https://keepa.com/api-docs/request-basics.html
- https://keepa.com/api-docs/plans-tokens.html

## Safe diagnostics

Stage 5F accepts only synthetic response objects and rehearses the existing
Stage 5E orchestrator with an in-memory ledger. It distinguishes documented HTTP
statuses, finite transport failure classes, bounded gzip decoding failures,
invalid JSON, duplicate keys, wrong market, invalid root, unexpected token
accounting and insufficient balance. A failed root blocks the batch; replay is
blocked. Reports contain fixed allowlisted reason codes and stage markers only.
They contain no response body, exception message, access key, URL with key,
current provider balance, or private category evidence.

No new live route, provider transport, API calls, credentials, database
migrations/writes, category registration, commercial research or orders.
The real Stage 5E workflow remains unchanged. This package is a rehearsal for
future diagnostic instrumentation; it cannot retrospectively recover the
suppressed details from the original run.

## Reconciliation and later recovery

1. Confirm the old ledger via the supplied read-only SELECT as owner. This is
   optional if the controller has already verified the BLOCKED state; never
   issue UPDATE, claim, block, or purge from this diagnostic package.
2. Review Keepa's account status and any provider-side request history
   covering the original attempt around 00:02 GMT on 19 December. Do not share
   the key or raw category data. A full token bucket does not prove that the
   request was free because tokens replenish. If the provider has no usable
   request history, keep cost classified as unknown.
3. Review Stage 5F test evidence. Any subsequent live diagnostic requires a
   separately reviewed and approved bounded authorization, a new immutable
   attempt/ledger identity that preserves the Stage 5E BLOCKED record,
   independently verified expiry/retention and permissions, and a hard
   no-replay rule. Do not use the former claim or its reservation.
4. No Stage 5F result itself authorizes provider access or registry release.
   A future release must instrument the actual transport safely and reconcile
   its accounting; the first attempt's cause may remain unknown.

The separate Phase 4.3H email trigger uncertainty also remains an independent
reconciliation item. Do not manually resend unconfirmed outbox records.
