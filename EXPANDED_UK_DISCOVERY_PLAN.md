# Amazon Monitor — expanded UK discovery transition
Offline planning prototype; **not a deployable live release**.

Stage 5P remains archived as a completed seven-day campaign. Its 28 requests and 252 tokens are not renewable via a reset. This proposal starts a separate, bounded campaign only after owner approval and integration tests. No credentials, product data, paid requests, database changes or emails are contained here.

## Proposed limits
- 49 distinct search families, arranged into 7 per day across 7 UTC days; 16 internal groups, not official Amazon browse taxonomy.
- Up to 20 returned identifiers per search, 10 selected per family, 70 detailed screens per day / 490 per campaign; repeated products across days are possible.
- Use only the previously verified UK search and up-to-six-ASIN batch request shape.
- Maximum 7 searches × 10 estimated tokens plus 70 detail tokens, up to 19 requests and 140 tokens daily; 133 requests / 980 tokens total. Stop on unknown dispatch or unexpected charge. Actual charges are not guaranteed by this offline calculation.
- Initial balance, provider terms and renewal, dates, cost ceiling and separate email approval must be checked before activation.
- No ingestibles, including animal food, treats, supplements and medicines. Seven proposed pet accessory search families are added, one per day. Live animals, flea and tick treatments, pet feeding products, electrical products, and safety-critical restraint products are outside this scope. Animal-contact products remain on hold until intended use, materials and safety are validated; the original live pet exclusion has not been removed. Safety and intended-use checks remain mandatory; proposed terms are not proof of product eligibility. New title/category classification and synthetic false-positive tests are required before launch.
- No stored provider identifiers outside approved retention, no raw-response persistence, no commercial recommendations or purchasing. Aggregate rejection counts should be retained only if permitted under provider terms and approved policy, independently of time-limited product evidence.

## To be integrated before activation
1. Add a dedicated finite campaign ledger and transactional dispatch caps, mutually exclusive with prior live workflows (no reset of Stage 5P).
2. Validate family classification and risk handling, enforce the existing private retention boundary, test role restrictions and concurrency.
3. Improve reporting: scan coverage, rejection counts where permitted, screening funnel and operational exceptions. Separate preliminary demand candidates from commercial verification.
4. Verify source-level pricing and authorized sourcing evidence, fee/VAT/FX and competition coverage before private-label or generic recommendation.
5. Run local/hosted offline tests and isolated database tests before seeking Neon migration or paid authorization. No workflow exists in this package; do not upload it as a live deployment.
6. Plan for delayed GitHub schedules and reports that follow research completion; no duplicated claims or retries after uncertainty.

## Reproduce the offline tests
```bash
python -m unittest discover -s tests -v
python broad_discovery_plan.py
```
Eleven offline tests passed at preparation. They validate planning, not live API performance or database controls.
