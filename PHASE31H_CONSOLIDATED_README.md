# Phase 3.1H — Consolidated Amazon verification

Add the four files at their exact paths. No replacements, secrets or production configuration changes. Requires the installed Phase 3.1A–G modules and their tests, plus existing provider and Phase 3.0D tests.

Run `Phase 3.1H Consolidated Amazon Verification` in GitHub Actions on main. Expect 390 passed, no skips, and 17/17 checks. The workflow fails on fewer than 390 reported cases, skipped/failed tests, or a failed consolidated check. Download the evidence ZIP and review both XML and JSON; a successful upload alone does not establish a pass. Evidence is retained for seven days.

Local run: 389 passed, one Streamlit skip (dependency unavailable). The workflow installs Streamlit. The verifier runs the existing A–G synthetic demonstrations, cross-checks counts and dashboard rows, exercises a synthetic 24-month series, validates arithmetic and filters, and checks declared safety flags. It is not a network sandbox or proof of production isolation. No live transport, purchase capability, production database or credentials are used by the new verifier. The existing modules are unchanged. The fixed fixture dates are intentional.

The suite is scoped to Amazon integration plus supporting regression tests; it does not rerun every legacy/eBay PostgreSQL test. Production readiness remains false. Live marketplace authorization, genuine historical demand, durable production storage, scheduled execution, deployed dashboard, and fully loaded profitability require separate evidence. Phase 3.2 can proceed in offline mode after hosted verification.
