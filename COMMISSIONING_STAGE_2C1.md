# Production commissioning — Stage 2C.1 (offline safeguards)

## Keepa
The legacy one-product dashboard preview is retired. Its compatibility function always returns a non-success status without using credentials, environment flags, or an injected opener. The dashboard no longer offers the request button. Configuration readiness is not live authorization or durable quota enforcement. Existing campaign/history ledger simulations are preserved. The low-level Phase 5.1B HTTPS transport contract is not an authorized production entry point; no live call may be enabled until the separately approved campaign reservation, settlement, quota, cost and expiry gates are integrated and verified. Do not configure a paid API key or enable provider networking as part of this stage.

## eBay
Initial Amazon UK pilot scope excludes live eBay acquisition. Existing synthetic Browse rehearsals remain available. The webhook intentionally continues to return non-2xx for unprocessed deletion events: never acknowledge events simply to clear failures. The previous production audit found an empty notification ledger, which does not demonstrate absence of eBay data in other stores, nor successful deletion processing. No webhook or account settings, data, credentials, or permissions are changed by this patch.

Before any live eBay integration, resolve the registered endpoint with eBay Developer Support, including missed notifications. Independently audit persistence across all databases, branches, logs, backups, exports and other systems. If eligible, request the official non-persistence exemption through the developer account; otherwise complete verified transactional deletion processing and delivery monitoring before any live acquisition. The operator must approve any account change, and the actual applicable status must be verified. No exemption or live compliance is claimed by this patch.

Official guide: https://developer.ebay.com/develop/guides/sell/marketplace-user-account-deletion

## Validation and release boundary
Phase 5.13 PR acceptance runs for the changed paths. The old preview and configuration tests verify zero calls even with a synthetic credential and enabled flags. The eBay synthetic contract and existing webhook tests remain in the full regression.
A passing offline test is not a production deployment, paid-provider entitlement, or eBay compliance sign-off. Merge and Render deployment require operator authorization. No subscription or live requests are authorized.
