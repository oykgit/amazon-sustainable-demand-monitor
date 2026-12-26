# Expanded UK integration checkpoint

Offline only. The existing Stage 5P campaign is not extended. No production policy, Neon schema, provider transport, email job or retention setting has changed.

The planner and synthetic rehearsal cover 49 internal search families, seven per day, including seven non-ingestible pet accessory families. Maximum per day: 70 selected ASINs, 19 requests and 140 estimated tokens. Maximum over seven days: 490 screens, 133 requests and 980 estimated tokens. These are bounds, not actual usage. Search and detail fixture accounting checks exact expected tokens, identity and duplicate/missing detail cases. Per-family counts are aggregated; raw products are not returned. New family eligibility remains held; successful fixtures do not establish demand, compliance or commercial opportunities.

Run the offline tests with `python -m unittest discover -s tests -p 'test_broad_discovery_plan.py'` and `python -m unittest discover -s tests -p 'test_expanded_discovery_integration.py'`. Nineteen tests passed locally.

Before a new live campaign: implement and test the family-specific safety/identity rules (including pet products and no ingestibles), historical screening reuse, provider request validation, permanent atomic daily/campaign reservations and no-retry settlement, expiry/purge, reporting and scheduled execution. Validate the existing provider contract and terms for this broader scope; independently test Neon integration on non-production data. Only after explicit authorization install the permanent schema and arm a new bounded campaign. No prior approval is reused.
