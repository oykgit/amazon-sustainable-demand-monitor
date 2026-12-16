# Master strategic and technical specification — Customer Intelligence & Product Innovation Engine
Revision: 2026-12-16 | Status: requirements accepted; implementation and activation pending

## Baseline and change control
Continue from verified Phase 5.1E. Preserve all existing validated code, database grants, expenditure limits and scheduler controls. Next implementation remains 5.1F. 5.1H is core acceptance, not expanded commercial activation. Phase 5.13 is expanded acceptance. Numbering is provisional pending full repository inventory. No subscriptions, production migrations, live requests or purchasing are authorized by this addendum.

## Architecture audit (available packages, not live repository)
- phase51b_keepa.py and phase51c_retrieval.py: product discovery and simulated history retrieval; no written-review adapter. Shared ledger caps remain 2 calls/24 reserved tokens per UTC day; review costs require separate explicit authorization without bypassing shared expenditure limits.
- phase51d_storage.py and migrations/phase51d_evidence.sql: UK-only SIMULATED records; five evidence kinds; commercial_eligible false. Preserve constraints. Propose separate review/aggregate/analysis/innovation records and separate controlled migration, least-privilege roles, retention/purge and expiry testing. Do not store reviewer personal identifiers unless necessary and authorized.
- phase51e_commercial.py annual/compare and phase50e_supplier.py assess_quote: reusable simulated financial and quotation assessment. Actual manufacturer discovery, version-specific quotes, cash flow and combined allocation are missing.
- phase50g_notifications.py Ledger: deduplication and mock delivery, not actual delivery confirmation. phase50f_streamlit.py and phase50h_pipeline.py: reusable dashboard and orchestration. Extend without replacing validated modules unnecessarily.
- phase51e-commercial-evidence.zip: archive integrity checked, report OFFLINE_COMMERCIAL_COMPARISON_READY; simulation only. Full repository and live configurations not inspected in this audit. Scheduler 4.3K acceptance still outstanding.

## Roadmap and proposed acceptance gates
| Phase | Deliverable | Minimum acceptance gate |
|---|---|---|
| 5.1F–H | Core reporting, orchestration, acceptance | Regression, duplicate delivery protection, unattended execution evidence; no paid activation |
| 5.2 | Architecture and licensing | Inventory all relevant modules; source/permission/retention/cost matrix; threat model and migration plan; fail closed for unknown terms |
| 5.3 | Authorized acquisition | Test permitted API contract, marketplace and ASIN/variant validation, expiry, retry and budget limits, 100% traceable records; no unauthorized scraping; actual access contingent on approval |
| 5.4 | Review analysis | Human-labelled synthetic or licensed evaluation set of >=200 excerpts, macro-F1 >=0.80 on agreed sentiment/issue taxonomy; dedup and source type separation; unsupported facts withheld |
| 5.5 | Competitor gaps | Provisional >=3 comparable products across >=2 brands; >=30 distinct eligible reviews per product where available; recurring themes across >=2 products; report denominators, sampling and missingness; aggregate-only sources use different explicitly labelled coverage rules |
| 5.6 | Innovation | Every proposal links to evidence, retained strengths, plausible mechanism, measurable test and IP/safety review; no invented complaints or unsupported benefits |
| 5.7 | Branding and packaging | Original briefs with positioning, logo direction, typography, colour, packaging material/durability, unboxing, labels, sustainability and cost; no claim of clearance before review |
| 5.8 | Improvement economics | Recalculate all three strategies, FBA/FBM, baseline versus improved landed costs, return scenarios and stress tests; no assumed price premium or return reduction in base case without evidence; protect reserve and budget |
| 5.9 | Manufacturer intelligence | Authorized sources, traceable capability evidence, quote dates/expiry, MOQ, lead time, identity, testing, sample and IP/compliance gates; absent evidence remains pending |
| 5.10 | Manufacturing and launch | Versioned specification, RFQ/sample/QC/test/branding/packaging briefs; no external commitments or purchase without owner approval |
| 5.11 | Post-launch | Test version-linked feedback, return reasons and before/after metrics; distinguish sales mix, seasonality and sample size; no causal claims without evidence |
| 5.12 | Integration | Dashboard and designated email reports, automated ingestion/scheduling, deduplication, fault recovery, freshness, privacy and retention tests; no recurring manual collection |
| 5.13 | Expanded acceptance | Full regression, production role/transport/retention/security tests, verified provider contracts and explicit spend approval; separate purchase authorization; no live claims from synthetic tests |

Thresholds above are provisional engineering gates, not guarantees of representativeness or profitability. Calibrate per category and source; inadequate coverage is PENDING_EVIDENCE, not failure of demand or zero complaints. Full review and aggregate-only data must never be treated as equivalent.

## Evidence and analysis contract
Review-level evidence: marketplace, ASIN/variant/version if known, source, authorized access scope, stable source ID or dedup fingerprint, rating, date, collection time, expiry, permitted text/snippet, language, verified-purchase flag if available, sampling scope. Aggregate evidence: source topic, provider-defined denominator and period, counts/rates only when available, coverage limits; never manufacture individual reviews from aggregates. Separate evidence, machine inference and proposed improvement. Flag suspicious patterns without declaring fraud. Track sentiment across all accessible ratings; classify defect, delivery, seller, packaging, version and uncertain causes. Include materials, dimensions, functionality, durability, appearance, colours, branding, usability, sustainability, value, expectations and retained strengths. Severity is separate from frequency; rare safety concerns require escalation. Review-derived frequency is not product defect incidence. Preserve traceability and report unknowns.

## Source and operating cost gates
Investigate Amazon Customer Feedback API first (UK supported in documentation, selected topics/snippets and trends; access and Ireland coverage not established), then licensed full-review providers if necessary. Product Opportunity Explorer is a useful benchmark, not permission to automate its UI. Keepa history is not a full-text review feed. Confirm contracts, permissions, storage/derived data/AI processing rights, rate limits, deletion obligations, monthly and per-request fees before integration. No bypassing marketplace restrictions. Local rules/optional local NLP first; any hosted model must meet data terms, privacy, cost and explicit authorization. Budget unknown costs as unknown, not zero. No paid activation now.
Sources: https://developer-docs.amazon.com/sp-api/docs/customer-feedback-api ; https://developer-docs.amazon.com/sp-api/docs/get-feedback-insights-asin ; https://sellercentral.amazon.co.uk/help/hub/reference/external/GNJ4YRTXWLMBY38U ; https://keepa.com/api-docs/

## Commercial and operational safeguards
Exclude all human and animal ingestibles; UK first, Ireland second, future international scope; 12 complete months sustained-demand evidence; EUR500–1000 starting capital, provisional 20% reserve; final owner purchasing authority; lawful sourcing, safety, labelling and IP clearance. Separate actual sales from rank and estimated monthly-sold. Model improvement cost, return and price scenarios, fixed costs, taxes, MOQ, working capital and replenishment; no guarantee of sales or net profit. Review feedback must never override failed demand, compliance or affordability gates. A generic product may be preferred over a private-label improvement. Dashboard/email must show sources, evidence period, products/brands, denominators, confidence, risks, benefits, costs, manufacturer capability and next action. Use existing reporting destination and ledger. No automatic external RFQ dispatch until separately authorized.

## Original requirements (verbatim)
# Additional Strategic Development Requirement: Customer Intelligence & Product Innovation Engine

## 1. Fundamental objective

Expand the Amazon Sustainable Demand & Commercial Opportunity Monitor to include a comprehensive automated Customer Intelligence & Product Innovation Engine.

The monitor must go beyond identifying products with sustained demand and recommending whether they are suitable for branded reselling, generic selling or private labelling.

It must also investigate what customers like and dislike about existing products and recommend commercially viable improvements that could make our own private-label products more attractive, competitive and profitable.

## 2. Automated customer review intelligence

For promising products, automatically analyse lawfully accessible customer reviews and feedback across the target product and competing brands.

The analysis must include:

- Positive and negative customer sentiment.
- Recurring customer complaints.
- Complaint frequency and severity.
- Product quality and durability.
- Manufacturing materials.
- Product design and functionality.
- Product dimensions.
- Ease of use.
- Packaging quality and appearance.
- Branding and product presentation.
- Colour preferences.
- Customer expectations.
- Value for money.
- Environmental sustainability concerns.
- Unmet customer needs.
- Features customers appreciate and wish to retain.
- Changes in customer satisfaction over time.

Analyse reviews across all star ratings.

Distinguish manufacturing defects from delivery problems, seller-specific complaints and issues that may have been corrected in newer product versions.

Identify potentially duplicated, suspicious or unrepresentative reviews.

## 3. Competitor product gap analysis

Compare customer feedback across multiple competing brands and products.

Identify:

- Common weaknesses across competing products.
- Features missing from existing products.
- Recurring packaging complaints.
- Poor branding and presentation.
- Opportunities for improved functionality.
- Opportunities for improved durability.
- Opportunities for improved materials.
- Opportunities for environmental improvements.
- Customer preferences that competitors have not adequately addressed.

Distinguish isolated complaints from recurring market-wide problems.

## 4. Automated product improvement recommendations

Translate customer feedback into practical recommendations for developing our own improved private-label products.

Recommend modifications concerning:

- Product design.
- Manufacturing materials.
- Product durability.
- Functionality.
- Dimensions.
- Appearance.
- Colour combinations.
- Ease of use.
- Branding.
- Packaging.
- Product presentation.
- Care and usage instructions.
- Environmental sustainability.
- Product differentiation.

For example, if the monitor discovers a commercially successful silicone spatula but identifies recurring complaints about weak handles, unpleasant odours, unattractive branding and inadequate packaging, it should recommend appropriate modifications to address those weaknesses in our own manufactured version.

The monitor must also identify successful features that should be retained.

Do not recommend copying protected designs, trademarks, packaging identities or other intellectual property.

## 5. Branding and packaging intelligence

Develop dedicated analytical capabilities for recommending improvements to:

- Brand positioning.
- Brand identity.
- Logo presentation.
- Packaging design.
- Packaging materials.
- Packaging durability.
- Colour combinations.
- Typography.
- Product presentation.
- Customer unboxing experience.
- Gift suitability.
- Product information.
- Labelling.
- Environmental performance.

Where commercially justified, generate preliminary branding and packaging briefs and proposed design concepts for subsequent review and approval.

All recommendations must be original, commercially realistic and compliant with applicable regulations.

## 6. Commercial assessment of proposed improvements

Every proposed modification must undergo a commercial feasibility assessment.

Evaluate:

- Frequency of customer complaints.
- Severity of the identified problem.
- Strength of supporting evidence.
- Expected customer benefit.
- Manufacturing feasibility.
- Additional manufacturing cost.
- Additional packaging and branding costs.
- Potential reduction in product returns.
- Potential improvement in customer satisfaction.
- Potential selling price increase.
- Evidence of customer willingness to pay.
- Regulatory implications.
- Expected profitability.
- Commercial risk.

Rank proposed improvements according to their expected commercial value.

Do not assume that a superior product will automatically generate higher sales or profits.

Reassess whether private labelling remains more commercially attractive than generic selling or branded reselling after accounting for the proposed improvements.

## 7. Manufacturer and supplier integration

Integrate the Customer Intelligence & Product Innovation Engine with the Supplier and Manufacturer Intelligence Engine.

Automatically generate preliminary:

- Product specifications.
- Manufacturing requirements.
- Material specifications.
- Product improvement instructions.
- Branding briefs.
- Packaging specifications.
- Quality-control requirements.
- Product testing requirements.
- Sample requests.
- Requests for quotations.

Identify manufacturers capable of implementing the recommended improvements.

Recalculate profitability using verified manufacturer quotations before issuing definitive investment recommendations.

Final production specifications must remain subject to sample inspection, compliance verification and business owner approval.

## 8. Continuous post-launch product improvement

After launching our own products, apply the same intelligence to customer reviews and feedback concerning our products.

Automatically identify:

- Emerging customer complaints.
- Manufacturing defects.
- Packaging problems.
- Branding weaknesses.
- Reasons for product returns where evidence is available.
- Declining customer satisfaction.
- Opportunities for further improvement.

Recommend modifications for subsequent manufacturing orders.

Compare customer satisfaction, returns, sales and profitability before and after implementing improvements.

Establish a continuous product improvement cycle:

Product discovery → Demand validation → Customer review analysis → Product improvement → Manufacturer selection → Commercial assessment → Product launch → Customer feedback → Further product improvement.

## 9. Data acquisition and evidence integrity

Investigate authorised sources of customer review data, including appropriate Amazon tools, licensed data providers and other permitted sources.

Recognise that Keepa's historical rating and review-count information does not necessarily provide access to full written customer reviews.

Do not bypass marketplace access restrictions or violate data licensing requirements.

The software must report:

- Number of reviews analysed.
- Review collection period.
- Relevant marketplaces.
- Products and competing brands analysed.
- Data sources.
- Complaint frequencies.
- Evidence quality.
- Data coverage limitations.
- Confidence levels.
- Missing information.

Clearly distinguish actual customer feedback from AI-generated interpretations and proposed improvements.

Never fabricate customer complaints or present synthetic test data as genuine customer feedback.

Where sufficient review evidence is unavailable, classify the analysis as incomplete or pending.

## 10. Proposed development phase allocation

Subject to reconciliation with the existing verified development roadmap, introduce these capabilities within Phase 5, as follows:

- Phase 5.3: Authorised Customer Review Data Acquisition.
- Phase 5.4: Customer Sentiment and Complaint Analysis.
- Phase 5.5: Competitor Product Gap Analysis.
- Phase 5.6: Product Design and Innovation Recommendations.
- Phase 5.7: Branding and Packaging Intelligence.
- Phase 5.8: Product Improvement Cost and Profitability Assessment.

Integrate these capabilities with subsequent manufacturer intelligence, commercial launch guidance and post-launch monitoring phases.

The proposed phase numbers are provisional. If these numbers conflict with existing development milestones, allocate appropriate alternative phase numbers without disrupting completed or ongoing work.

## 11. Architectural preparation

During the next appropriate architectural assessment, investigate existing software readiness for:

- Customer review data storage.
- Review source tracking.
- Sentiment analysis.
- Complaint classification.
- Product feature comparison.
- Competitor intelligence.
- Product improvement records.
- Branding and packaging specifications.
- Manufacturing requirements.
- Improvement cost calculations.
- Evidence confidence assessment.
- Automated reporting.
- Dashboard integration.
- Data provider integrations.

Reuse existing components wherever possible.

Identify technical dependencies, additional operating costs, data licensing requirements and any necessary database changes.

## 12. Automation and reporting

Maintain the original objective of maximum lawful automation.

The monitor must automatically deliver customer intelligence and product improvement recommendations through the existing dashboard and designated email reporting infrastructure.

Reports should explain:

- What customers dislike about existing products.
- What customers appreciate.
- How our own product could be improved.
- How our branding and packaging could be improved.
- Which improvements should receive priority.
- How much the improvements may cost.
- Whether the improved product remains commercially viable.
- Which manufacturers could implement the improvements.
- What action should be taken next.

Do not introduce recurring manual review collection or manual customer feedback analysis as permanent operating requirements.

## 13. Mandatory safeguards

Preserve all previously established strategic requirements, including:

- Mandatory exclusion of all human and animal ingestible products.
- Minimum 12-month sustained demand validation.
- Branded reselling, generic selling and private-label strategy comparison.
- Initial investment budget of €500–€1,000.
- UK as the primary research marketplace.
- Ireland as the secondary research marketplace.
- Future international scalability.
- Lawful data collection.
- Evidence-based recommendations.
- Intellectual property protection.
- Product safety and regulatory compliance.
- Final purchasing authority remaining with the business owner.

## 14. Immediate development instruction

Incorporate this requirement into the master strategic and technical development specification.

Audit the existing architecture and reconcile this requirement with the current verified development roadmap.

Do not restart development, overwrite validated components, prematurely activate paid data providers or interrupt the current development phase.

Identify the most appropriate implementation stage and establish measurable acceptance criteria.

Continue from the last verified development milestone.

The ultimate objective is for our monitor to identify what customers are buying, understand what they dislike about existing products, recommend how we can manufacture superior versions under our own brand, and continuously improve those products while maintaining commercial profitability.