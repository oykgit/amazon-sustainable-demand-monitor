# Phase 5.11 — Post-launch monitoring and customer feedback

## Installation
Add the four new files to the main branch at their exact paths. Do not replace previous phase files. Requires the Phase 5.2–5.10 chain and Phase 5.0E with its existing dependencies (5.0B–D and 4.4A–B). Run **Phase 5.11 - Offline post-launch monitoring and feedback** manually in GitHub Actions. Expect 336 earlier tests plus 48 new tests (384 total) and OFFLINE_POST_LAUNCH_MONITORING_READY. Download phase511-feedback-evidence.zip and send it for verification. The companion local JSON report is for reference only; do not upload it.

## Design and safeguards
- Rebuild upstream launch drafts from their original simulated inputs. Bind each simulated comparison to the full specification and version digests, source IDs, batches, UK marketplace and FBA/FBM channels. Do not represent a draft version as a genuine SKU, ASIN or release.
- Compare equal non-overlapping 28-day synthetic shipment cohorts with matched 30-day return follow-up. Future dates are invented test data. Validate timestamps, expiry, uniqueness, denominators, counts, financial values and evidence identity. Missing metrics remain unknown, not zero.
- Compare shipped/returned units, return reasons, ratings and negative review topic proportions separately by fulfilment channel, not pooled. Review labels are fixture annotations, not actual customer feedback. Multiple complaint topics can overlap. Return reasons are exclusive per returned unit; unclassified returns remain visible.
- Descriptive flags: minimum denominator 30 in both cohorts for rate/rating comparisons, rate change at least five percentage points, rating decrease at least 0.3, mix shift at least ten percentage points. Any reported safety topic triggers review regardless of sample size. These thresholds are provisional operational heuristics, not statistical significance, verified product quality or causal inference.
- Model fictional net receipts after refunds and scenario sales tax minus full cycle costs before income tax. No real sales, expenses or profit are asserted. Changes in channel mix, buyer composition and seasonality prevent causal attribution; no automatic repricing or replenishment.
- Group triggered topics into a traceable investigation worklist. Do not authorize a new design. Repeat upstream safety, IP, quality, economics and owner gates for any proposed actual modification.
- All outputs remain offline. No external API, production database, scheduler, messages, customer accounts, listings, orders, stock, purchasing, suppliers, subscription or commercial launch. Manual GitHub validation only. Live acquisition, durable storage and delivery are not implemented here.

## Expected fictional sample
FBA returns 20% to 10%; FBM 10% to 15%; mean ratings rise 0.50 in each channel. Durability complaints fall from 25% to 10%, while packaging complaints rise from 7.5% to 25% of reviews. A change in the FBA/FBM sales mix is flagged. These are engineering fixtures, not a forecast or actual performance.
