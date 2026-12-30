# Expanded commercial assessment — offline acceptance

This change does not replace the live seven-day campaign, enlarge its budget, extend
retention, authorize other providers, or send messages or orders. The existing
Keepa demand method and exclusions are unchanged. The application previously
displayed a hard-coded zero for confirmed commercial opportunities; email and
dashboard now explicitly display commercial verification as not enabled.

## Screening diagnostics
- Count existing outcome codes on the authenticated dashboard, without exposing
  extra product details or storing additional records.
- Add an optional email-claim wrapper to group the already-authorized visible
  evidence into operational outcome counts. It invokes the existing outbox claim
  exactly once; expired or inconsistent evidence is not reported as zero failures.
- This migration must pass disposable PostgreSQL tests and be separately approved
  before installation. It adds one restricted function, no tables or retention changes.
- Until installed the old claim is used; dashboard counts work without the migration.
- The previous days' expired evidence cannot be recovered. Counts report visible
  screens, not unique products across days.

## Offline commercial assessment
A GBP-pence scenario engine checks scope, freshness, explicit evidence sources,
market price, competition, supplier quote and product match, landed costs,
marketplace and fulfilment fees, VAT/tax, FX, safety, IP, seller eligibility and
strategy match. It evaluates reselling, generic and private-label scenarios
independently, calculates unit contribution, indicative net after allocated
launch costs, cash ROI, margin, cash needed in EUR and a simple downside scenario.
Incomplete evidence cannot produce a positive status. All results, including
evidence-ready synthetic fixtures, have confirmed=false and purchases_enabled=false.

Illustrative defaults, not user-authorized acceptance criteria: 20% capital
reserve, 20% margin, 25% cash ROI; 10% lower sale price and 10% higher variable
costs. The €500–€1,000 budget is preserved. The engine is not a full cash-flow
or tax calculation, and sales rank is not unit sales. Do not rely on the
synthetic model to buy inventory or replace professional tax advice.

## Remaining live integration
1. Observe the actual outcome distributions (within the approved retention window)
   and validate the provider contract before considering any threshold adjustment.
2. Connect independently authorized sources: actual current marketplace
   offer/brand/seller data; seller eligibility and applicable fee quotes; verified
   supplier offers (SKU/specification, MOQ, landed quote, business identity,
   destination and incoterms); documented FX and correct tax treatment for
   Ireland-based seller trading in the UK.
3. Establish evidence of safety, labelling and intellectual-property compliance
   for the exact product/strategy. Generic/private-label status is not a licence
   to reproduce another brand's protected design.
4. Bind every numeric input to immutable validated provider evidence, establish
   retention/permissions, settlement and costs for each source, and connect the
   assessment to the authorized daily candidate flow. No manual CSV dependence.
5. Test real evidence collection with separate approvals, then deliver ranked
   assessment results to the authenticated workspace. Keep sensitive,
   time-limited data out of email. A recommendation is conditional evidence,
   not a guarantee of sales/profit or an instruction to purchase.

No live supplier API, fee API, compliance decision or verified opportunity
was produced by this branch.
