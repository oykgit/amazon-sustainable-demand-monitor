# Phase 3.0G — Automated Collection Rehearsal

Requires the installed Phase 3.0C, D and E modules and commercial_privacy.py. Four new files only; no dashboard, production webhook, database or credentials changes. Add the Python module and test before the workflow.

Run `python -m pytest -q tests/test_phase3g_collection.py tests/test_phase3e_storage.py tests/test_phase3d_matching.py tests/test_phase3c_browse.py` (86 passed locally). Run `python phase3g_collection.py --simulate-retry --output phase3g_collection_report.json`.

The GitHub workflow is manually runnable and scheduled daily at 07:23 UTC on the default branch. GitHub may delay scheduled runs. Each run uses six synthetic structured records, two markets, temporary SQLite, and bounded simulated retries (429 then 200 per market). The report is uploaded for seven days. Duplicate suppression is within a run only; no cross-run history is persisted. GitHub workflow concurrency prevents simultaneous runs in this group. No production secrets are supplied. Standard GitHub failure notifications apply according to account settings; no Brevo or dashboard status integration is added.

Expected: COMPLETE, 2 markets, 4 simulated attempts, 2 simulated retries, 6 observations, 6 duplicate insertions prevented, 2 records per decision class. An incomplete report exits nonzero. No network calls or live database writes occur in the collection module. There is no live API transport, quota accounting, retry delay, persistent storage, purchase recommendation or production activation. Do not treat fixture data as real products. Outstanding eBay compliance, API access approval, restoration and retention safeguards must be resolved before live collection.
