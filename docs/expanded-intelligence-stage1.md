# Stage 1: offline rejection recovery

The 1 January 2027 aggregate report held 44 of 70 screens for variant or redirect review. A hold is not a demand failure. The new offline assessor classifies why a baseline result stopped and evaluates a concrete child from an already-received, in-memory product response.

- No network, provider calls, database writes, email sends, or persistent evidence.
- All existing UK family, risk, material, and intended-use rules continue to apply. Child attributes are included in those checks.
- Parent and redirect ASINs are never substituted. Missing or contradictory IDs, duplicate variations, missing attributes and parent-change evidence remain held.
- Variant-specific monthly sold evidence is reviewed separately; rank history alone is not treated as a child-sales measure. The provisional field interpretation must be verified before live use.
- A child research lead is an offline review classification, never a new preliminary demand pass, verified commercial opportunity, or buying recommendation.
- The batch audit deduplicates product IDs and returns only bounded aggregate baseline/route/reason counts; it does not persist identifiers or raw provider values.

## Acceptance and release boundary

Run `python -m unittest discover -s tests -p 'test_expanded_rejection_recovery.py' -v`.
Synthetic fixtures demonstrate the decision paths, not actual recovery rates. Existing campaign tests must still pass unchanged. No production workflow imports this module. The final authorized seven-day campaign remains unchanged.

For a separate future approved campaign, validate the provider's variant/redirect and history contract, then wire a shadow aggregate into the existing authorized response path, without extra requests, before the existing evidence expiry. Compare both classifications against the original baseline. Only after verified evidence and a separately reviewed release gate may a recovered child enter an extended research queue. Barcode/pack verification, supplier and commercial validation are not Stage 1 acceptance criteria.

No campaign extension or provider request is authorized by this code.
