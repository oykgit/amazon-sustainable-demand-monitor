# Stage 5L - Final evidence settlement and timing recovery

## Incident and design

Stage 5K dispatched and settled six accepted Keepa envelopes (one token each).
The Stage 5E freshness limit passed at 15:52:29 GMT on 19 December 2026,
between step 6 dispatch and settlement. The session ended BLOCKED with
EVIDENCE_SETTLEMENT_UNCONFIRMED and zero stored evidence. This strongly
supports a timing-gate failure, not proof of valid category matches.
The lost in-memory category responses cannot be recovered from the ledger.

Stage 5L is a separate singleton with its own attempts and restricted evidence.
No old schema, settled attempts, flags or source files are overwritten.
The owner-only ready predicate requires the exact prior blocked states
including all six accepted, fully accounted 5K attempts and no old evidence.
No reset, retry, reconstruction of missing data, or new API call is authorized
by installation or offline acceptance.

The three timestamps (5E, 5K and 5L) must be fresh and cover the *entire*
authorization window plus an extra minute, at claim, dispatch and finish.
A maximum 15-minute authorization window is permitted; at least five minutes
must remain before claiming. Dispatch stops 90 seconds before expiry; the
transport deadline is one minute before expiry, reserving finalization time.
The live workflow refreshes and verifies all three purge results before claim.
Other policy, cost, response validation, atomic insert and revocation gates
remain fail-closed. A DB outage, invalid response, workflow queue delay,
clock mismatch, revocation or unexpected failure may still block completion.
No automatic retry. Prior Stage 5K transport and assessment code is reused.

## Installation in GitHub (offline acceptance only)

Add the eight new files to the main branch at their exact paths:

- stage5l_evidence_settlement.py
- tests/test_stage5l_evidence_settlement.py
- tests/test_stage5l_postgres.py
- sql/stage5l_evidence_settlement.sql
- .github/workflows/stage5l-offline.yml
- .github/workflows/stage5l-retention.yml
- .github/workflows/stage5l-controlled-recovery.yml
- STAGE5L_SETTLEMENT_RECOVERY.md

Create repository variables STAGE5L_DISCOVERY_ENABLED=false and
STAGE5L_RETENTION_ENABLED=false. Keep STAGE5K_DISCOVERY_ENABLED,
STAGE5I_BATCH_ENABLED, STAGE5G_ROOT_ENABLED and STAGE5E_CATEGORY_ENABLED
false. Keep STAGE5K_RETENTION_ENABLED and STAGE5E_RETENTION_ENABLED true.
No new secret is needed.

Run **Stage 5L - Settlement recovery offline acceptance** on main.
The regression job is expected to run 313 tests (300 mock/offline and
13 disposable 5E Postgres), and the postgres job 83 (12 5G, 20 5I,
21 5K, 30 5L), total 396. Both jobs must pass before schema installation.
Download stage5l-regression-evidence and stage5l-postgres-evidence.
Expected offline marker: OFFLINE_SETTLEMENT_RECOVERY_READY_NOT_AUTHORIZED.
Local verification: 300 mock/offline tests passed. The PostgreSQL cases
were not executed in the local environment and must be verified in CI.

## Later controlled activation - NOT authorized yet

1. After hosted acceptance, request explicit permission to install disarmed
   SQL on Neon. Validate on a disposable branch before production;
   inspect effective permissions and prior accounting. Never reapply/reset.
2. Enable STAGE5L_RETENTION_ENABLED=true, run **Stage 5L - Private recovery
   retention purge** (STAGE5L_RETENTION_CHECKED) and refresh both earlier
   purges (PRIVATE_RETENTION_CHECKED, NATIVE_DISCOVERY_RETENTION_CHECKED).
3. Reconfirm current applicable terms, internal processing and retention
   rights, backup/PITR limits, subscription/renewal, token balance >=6 and
   explicit permission for ONE new recovery session of up to six requests.
   The previous six-token session is consumed. Owner may arm once with
   expiry at most 15 minutes away (recommend 12 minutes), evidence_until
   at least one minute after expiry and no more than two hours from now,
   and at least one day before renewal. All three purge stamps must remain
   valid through the full activation window + one minute. SQL arming is
   deliberately not included. Verify ARMED and policy_ready=true before
   enabling STAGE5L_DISCOVERY_ENABLED=true.
4. Run **Stage 5L - Controlled settlement recovery** once, main branch,
   approval AUTHORIZE_ONE_STAGE5L_UP_TO_SIX_KEEPA_REQUESTS.
   A preflight refreshes all retention stamps and verifies the exact
   success markers. If a queued run cannot start with at least five
   minutes of authorization remaining, the claim will refuse without
   dispatch. Do not retry without a full review and separate authorization.
5. On every outcome disable STAGE5L_DISCOVERY_ENABLED; leave all retention
   flags enabled. Live success marker:
   PRIVATE_SETTLEMENT_RECOVERY_EVIDENCE_READY_REVIEW_REQUIRED.
   Review the accounting and owner-only stage5l.read_private_evidence()
   before expiry. Even success may yield zero valid category matches.
   Do not register any categories automatically.

## Data boundary

No product API calls, commercial research, category registration, sales,
orders or purchases. At most five fixed UK category-name searches and one
dynamic category lookup using only discovered IDs, at most six documented
tokens (provider-side costs not externally enforceable). No redirects or
retries. Restrict evidence to the same five family/result-code rows with
provisional category and parent IDs only. No raw responses, balances,
names, credentials, or provider statistics in logs or permanent ledgers.
Evidence expires at the earlier of two hours from collection or the
owner-authorized evidence deadline; revocation hides it immediately.
Physical deletion is via scheduled purge (may be delayed); prior approved
backup/PITR limits are separate. Verify deletion; no promise of exact-time
physical removal. No live use without renewed explicit authorization.

## Known limitations

No old response payload was available to recover or inspect. The timing
diagnosis is strongly supported by timestamps, but other unobserved
finalization failures cannot be excluded. PostgreSQL CI and a new controlled
live session are required to validate the correction in production.
