# Commercial research bridge

## What runs now (after deployment)
Existing authorized, time-limited UK product screens are transformed automatically
on the authenticated dashboard into a ranked research queue. Ranking is by
demand-signal coverage and existing indicative landed-cost ceiling; offer count
is a listing-level tie-break, not proof of market saturation. No new Keepa
requests, budget/retention changes, email duplication, storage or purchases.
If there are no preliminary screens, the queue explicitly reports that.

The €500–€1,000 budget, strategy comparison and calculation engine already
exist in the offline assessment. Without a verified quote, tax/fees, FX and
product/supplier compliance evidence, net profit, ROI, required capital and
strategy are intentionally unknown.

## Variant bottleneck
The 30 December run showed 41 variant/redirect holds. The shadow variant
review uses documented child-specific monthlySoldHistory, not shared rank
alone; it requires exact child attributes, nonredirect identity, all existing
risk checks and a positive observation in each 12-month block. Sparse change
history, parent changes and unknown metadata remain held. It is not connected
to the current campaign and never confirms a variant as an opportunity.
A future release must validate the field availability with an authorized bounded
session and represent variant-specific provenance in the ledger.

## Source adapters and blockers
Fixed-host Amazon SP-API adapters for UK catalog identifiers, offer samples,
seller listing restrictions and fee estimates; eBay Browse GTIN search for
retail leads only. The bounded orchestration is up to seven requests including
OAuth, with a durable permit/settlement interface, no retry and no purchase
endpoints. Tests are mocked. There is deliberately no production entrypoint or
durable external-source ledger yet; do not activate by setting variables alone.

Amazon seller authorization and credentials: LWA client ID, secret, refresh
token, seller ID, appropriate Pricing/Product Listing roles. Confirm whether
the operator already has an Amazon UK seller account and SP-API app. eBay
production OAuth credentials and Browse access need separate confirmation.
The source-sharing permission and retention terms must cover the proposed
identity lookup between providers. No credentials in source code or chat.

eBay retail leads are NOT wholesale suppliers, factory quotations, pack-size
matches or landed costs. A genuine wholesale/manufacturer feed with matching
specification, MOQ, price tier, shipping, duty, tax, lead time and quality
evidence is necessary. For private label, differentiation, own-brand rights,
manufacturer capability and final product specification are also necessary.
Before enabling live external calls, implement and validate a durable bounded
ledger, confirm source permission and retention, then obtain explicit session
authorization. Real profitability also needs seller-specific VAT/duty and FX,
Amazon fees, advertising, returns, handling and other costs. Do not equate
model estimates with guaranteed profit.

## Provider references checked
- https://keepa.com/api-docs/product-object.html
- https://developer-docs.amazon/sp-api/reference/getcatalogitem
- https://developer-docs.amazon/sp-api/reference/getitemoffers
- https://developer-docs.amazon/sp-api/reference/getlistingsrestrictions
- https://developer-docs.amazon/sp-api/reference/getmyfeesestimateforasin
- https://developer-docs.amazon/sp-api/docs/connecting-to-the-selling-partner-api
- https://developer.ebay.com/api-docs/buy/browse/basics/overview.html

No commercial opportunity has been confirmed by this release.
