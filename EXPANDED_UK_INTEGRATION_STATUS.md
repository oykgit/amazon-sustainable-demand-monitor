# Expanded UK production integration (development branch)

The completed Stage 5P campaign is not extended. No production Neon schema, provider transport, email job or retention setting has changed. The new live entrypoint is hard-disabled. No Keepa calls or emails were made.

## Implemented
- 49 internal search families, seven per day, including seven non-ingestible pet accessory families.
- Conservative title/category identity and risk screening for every family; some materials and intended uses remain held, including direct animal contact accessories pending safety review. Exact provider category labels still require live validation. No ingestibles.
- Reuse of the Stage 5P 365-day sales-rank and price history method: preliminary demand proxy only, not verified sales or profitability.
- Sequential bounded runner: immutable daily plan, permit before transport, no retry after uncertain results, strict token and response identity checks, daily deduplication and private evidence rows only.
- Draft additive disarmed PostgreSQL migration, restricted ingestion/reader roles, seven UTC days, per-request reservation and settlement, 2-hour evidence expiry, coverage dashboard queries, no-retry email outbox, and aggregate-only email formatter. Provider-derived evidence is not stored indefinitely.
- Offline fixtures and disposable PostgreSQL integration tests. Locally 76 tests passed and 7 PostgreSQL tests were skipped (no local server). Branch CI uses disposable PostgreSQL and no production credentials.

Daily maximum: 70 selected ASINs, 19 requests and 140 estimated tokens. Weekly maximum: 490 screens, 133 requests and 980 estimated tokens. Counts are bounds, not actual usage; ASINs may repeat across different days.

## Before live release
Obtain passing isolated PostgreSQL evidence, review the broader Keepa contract/terms and category metadata, complete the allowed provider transport integration and authenticated dashboard/scheduler wiring, and verify prior retention gates. Then request explicit authorization for the production Neon schema and a fresh bounded campaign. No prior approval is reused. No supplier, fees, tax, safety or IP verification has been automated by this change.

## Integration follow-up
Initial disposable CI run 52012788181 passed all 83 tests (including seven PostgreSQL tests). Added fixed-host transport allowlist and gated operations, restricted-reader workspace, and manual-only draft operational workflow. Live, retention and email release constants remain false. Actual schedules remain intentionally disabled until release review; proposed UTC schedule is purge every 15 minutes, discovery 13:17 and email 14:09, subject to prior purge timing and quota review. Local follow-up: 80 passing tests plus 7 skipped PostgreSQL tests pending CI.
