"""Offline versioned manufacturing and launch-planning drafts; no external execution."""
import argparse
import hashlib
import json
from pathlib import Path

from phase52_architecture import canonical
from phase55_competitor_gap import demo_inputs, NOW, START, END
from phase56_innovation import recommend
from phase57_branding import build_brief
from phase58_economics import assess, demo_scenario
from phase59_manufacturer import match, demo_directory

SCHEMA_VERSION="5.10.1"
APPROVALS=(
    "verified_sustained_demand_12_complete_months","actual_customer_intelligence",
    "owner_approved_product_specification","supplier_identity_and_capability_verified",
    "current_quote_and_payment_delivery_scope_verified","independent_sample_inspection",
    "product_safety_and_regulatory_review","ip_and_brand_clearance","label_and_packaging_review",
    "qualified_test_and_qc_acceptance","live_economics_and_capital_reserve_verified",
    "listing_and_channel_eligibility","owner_external_enquiry_approval","owner_sample_purchase_approval",
    "owner_production_purchase_approval","owner_listing_and_launch_approval",
)
LAUNCH_STAGES=(
    ("DEMAND_AND_SCOPE",("verified_sustained_demand_12_complete_months","actual_customer_intelligence"),
     "Validate non-ingestible category, equivalent-use demand, competition and UK scope."),
    ("SPECIFICATION_AND_DESIGN",("owner_approved_product_specification","ip_and_brand_clearance","product_safety_and_regulatory_review"),
     "Confirm intended use, independent design, material and product-specific requirements."),
    ("SUPPLIER_AND_RFQ",("supplier_identity_and_capability_verified","owner_external_enquiry_approval","current_quote_and_payment_delivery_scope_verified"),
     "Only after separate owner authorization, obtain and independently validate current supplier quotations."),
    ("SAMPLE_AND_VALIDATION",("owner_sample_purchase_approval","independent_sample_inspection","qualified_test_and_qc_acceptance","label_and_packaging_review"),
     "Only after separate owner authorization, obtain samples and execute qualified inspection and testing."),
    ("COMMERCIAL_REASSESSMENT",("live_economics_and_capital_reserve_verified","listing_and_channel_eligibility"),
     "Recalculate FBA and FBM alternatives, demand, cash cycle, replenishment and fully verified costs."),
    ("PRODUCTION_AND_RECEIPT",("owner_production_purchase_approval","qualified_test_and_qc_acceptance"),
     "Await explicit production purchase approval and version-linked receipt inspection."),
    ("LISTING_AND_LAUNCH",("owner_listing_and_launch_approval","listing_and_channel_eligibility","label_and_packaging_review"),
     "Publish only approved verified product information after receipt and separate launch approval."),
)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def _doc(kind,spec_id,body):
    base={"document_type":kind,"schema_version":SCHEMA_VERSION,"product_specification_id":spec_id,
          "status":"INTERNAL_SYNTHETIC_DRAFT_ONLY","body":body,"external_release_authorized":False}
    return dict(base, document_sha256=digest(base), document_id="D510-"+digest(base)[:24])

def _qc_check(metric, direction, protocol, proposal_id=None, source_refs=None):
    return {"proposal_id":proposal_id,"evidence":source_refs or [],"metric":metric,
            "directional_target":direction,"protocol_draft":protocol,"sample_size":None,
            "acceptance_limit":None,"baseline_result":None,"sample_result":None,
            "status":"PENDING_QUALIFIED_PROTOCOL_AND_EVIDENCE","release_decision":None}

def prepare_launch(products,rows,now,period_start,period_end,scenario,directory):
    # Recompute originals. Never trust a caller-provided report or shortlist.
    manufacturer=match(products,rows,now,period_start,period_end,scenario,directory)
    innovation=recommend(products,rows,now,period_start,period_end)
    branding=build_brief(products,rows,now,period_start,period_end)
    economics=assess(products,rows,now,period_start,period_end,scenario)
    hashes={"phase56_sha256":digest(innovation),"phase57_sha256":digest(branding),
            "phase58_sha256":digest(economics),"phase59_sha256":digest(manufacturer)}
    if manufacturer["phase58_report_sha256"]!=hashes["phase58_sha256"] or economics["phase57_report_sha256"]!=hashes["phase57_sha256"] or branding["phase56_report_sha256"]!=hashes["phase56_sha256"]:
        raise ValueError("upstream provenance mismatch")
    proposals=innovation["proposals"]
    approved={k:"PENDING_REAL_VERIFICATION_OR_OWNER_APPROVAL" for k in APPROVALS}
    blockers=list(manufacturer["blockers"])
    if not proposals: blockers.append("NO_PROVISIONAL_INNOVATION")
    if not manufacturer["research_priority"]: blockers.append("NO_SYNTHETIC_SUPPLIER_PASSING_ALL_GATES_AND_STRESS")
    blockers+=["ACTUAL_LAWFUL_CUSTOMER_AND_DEMAND_EVIDENCE_PENDING","REAL_SUPPLIER_AND_QUOTATION_VERIFICATION_PENDING",
               "SAMPLE_SAFETY_IP_AND_COMPLIANCE_PENDING","LIVE_FINANCIAL_REASSESSMENT_PENDING","OWNER_AUTHORIZATION_PENDING"]
    result={"status":"OFFLINE_MANUFACTURING_LAUNCH_READY","schema_version":SCHEMA_VERSION,
            "evidence_kind":"SIMULATED","marketplace":"UK","upstream_digests":hashes,
            "draft_status":"PENDING_EVIDENCE" if not branding["brief"] or not proposals else "INTERNAL_SYNTHETIC_DRAFT_ONLY",
            "launch_status":"BLOCKED_NOT_AUTHORIZED","launch_blockers":sorted(set(blockers)),
            "approvals":approved,"documents":[],"product_version_id":None,"specification_sha256":None,
            "selected_supplier":None,"selected_quote":None,"selected_channel":None,"actual_asin":None,"actual_sku":None,
            "supplier_evaluation":[{"supplier_id":s["supplier_id"],"status":s["status"],"missing":s["missing"],"failures":s["failures"],
                "quotes":[{"quote_id":q["quote_id"],"channel":q["channel"],"status":q["status"],"quote_sha256":q["quote_sha256"]} for q in s["quotes"]]} for s in manufacturer["suppliers"]],
            "synthetic_research_priority":manufacturer["research_priority"],
            "budget":{"currency":"EUR","synthetic_budget_eur":economics["budget_eur"],
                      "modeled_reserve_eur":economics["protected_reserve_eur"],"modeled_spending_limit_eur":economics["spending_limit_eur"],
                      "real_budget_verified":False,"actual_profit_eur":None,"replenishment_plan":None},
            "launch_stages":[{"stage":name,"required_approval_keys":list(keys),"status":"BLOCKED_PENDING_APPROVAL","action_description":desc} for name,keys,desc in LAUNCH_STAGES],
            "post_launch_handoff":None,
            "provider_requests":0,"production_writes":0,"authorized_spend_eur":0,"emails_sent":0,"supplier_messages_sent":0,
            "rfqs_sent":0,"sample_orders":0,"purchase_orders":0,"listings_created":0,"ads_created":0,
            "live_enabled":False,"production_ready":False,"commercial_eligible":False,"purchases_enabled":False,
            "prototype_authorized":False,"manufacturing_authorized":False,"external_dispatch_authorized":False,
            "listing_authorized":False,"launch_authorized":False}
    # Withhold all documents on upstream coverage or safety block. A supplier
    # economics block permits ONLY generic unaddressed feasibility drafts.
    if not branding["brief"] or not proposals:
        return result
    b=branding["brief"]
    concept_requirements=[{"proposal_id":p["proposal_id"],"feedback_topic":p["topic"],
                           "evidence":p["evidence"],"change_to_investigate":p["proposed_change"],
                           "mechanism_hypothesis":p["mechanism_hypothesis"],"retained_strengths":p["retained_strengths"],
                           "mixed_signals":p["mixed_signals"],"metric":p["validation_plan"]["primary_metric"],
                           "directional_target":p["validation_plan"]["directional_target"],
                           "status":"UNVERIFIED_CONCEPT_NOT_PRODUCTION_INSTRUCTION"}
                          for p in proposals]
    spec={"schema_version":SCHEMA_VERSION,"status":"UNAPPROVED_CONCEPT_SPECIFICATION",
          "marketplace":"UK","comparison_group":innovation["comparison_group"],"comparison_period":innovation["comparison_period"],
          "source_innovation_sha256":hashes["phase56_sha256"],"source_branding_sha256":hashes["phase57_sha256"],
          "branding_brief_id":b["brief_id"],"proposal_ids":[p["proposal_id"] for p in proposals],
          "product_identity":{"actual_asin":None,"actual_sku":None,"actual_brand":None,"intended_use":None,
                              "non_ingestible_scope_required":True,"commercial_identity_verified":False},
          "design_requirements":concept_requirements,
          "physical_specification":{"dimensions_mm":None,"mass_g":None,"material_grade":None,"material_composition":None,
                                   "tolerances_mm":None,"colour_selection":None,"drawings":None,"tooling":None,
                                   "status":"ENGINEERING_SPECIFICATION_REQUIRED"},
          "manufacturer_requirements":["Demonstrate proposal-specific capability and independent design",
             "Provide material traceability and qualified characterization appropriate to intended use",
             "Provide version-controlled process, inspection, batch traceability and change-control plan",
             "Provide sample, test, delivery and cost evidence before production approval"],
          "ip_and_safety":{"status":"PENDING_QUALIFIED_REVIEW","ip_cleared":False,"safety_cleared":False,
             "requirements":["No copying protected designs or marks","Verify actual intended use and foreseeable misuse",
                             "Establish applicable product and market-specific requirements before specifying test limits"]}}
    spec_hash=digest(spec);spec_id="SPEC510-"+spec_hash[:24]
    result.update(product_version_id=spec_id,specification_sha256=spec_hash)
    documents=[_doc("PRODUCT_SPECIFICATION",spec_id,dict(spec,specification_id=spec_id,specification_sha256=spec_hash))]
    documents.append(_doc("MANUFACTURER_RFQ",spec_id,{
        "recipient":None,"supplier_id":None,"dispatch_authorized":False,"binding_order":False,
        "subject":"Draft request for capability and itemized quotation",
        "requested_quantity":None,"requested_delivery_date":None,"requested_price":None,
        "body_requirements":[
            "Confirm ability to implement each proposal independently, with traceable process and material evidence.",
            "Return itemized unit, tooling, design, testing, sample, packaging and label costs; quote currency, issue date and expiry.",
            "Provide quantity tiers, MOQ, pack multiple, lead time, payment terms and full delivery scope for each intended channel.",
            "Specify assumptions, exclusions, taxes, freight, duties and responsibility for each cost; prevent duplicate cost charging.",
            "Provide candidate drawings, materials, testing and quality-control evidence for owner and qualified reviewer consideration.",
            "No production, exclusivity, payment, sample shipment or other commitment is authorized by this draft."],
        "proposal_ids":spec["proposal_ids"],"quote_schema_reference":"Phase 5.9 full landed cost contract",
        "operating_scope":"PRIVATE_LABEL feasibility; UK; compare FBA and FBM; no supplier chosen"}))
    documents.append(_doc("SAMPLE_REQUEST",spec_id,{
        "recipient":None,"supplier_id":None,"quantity":None,"sample_cost_eur":None,"shipping_address":None,
        "dispatch_authorized":False,"sample_order_authorized":False,
        "requirements":["Request samples made to the final mutually reviewed specification including version identifier.",
                        "Obtain sample material and batch traceability, process description and inspection documentation.",
                        "Confirm sample quotation, delivery scope, test protocol, quantity and independent inspection before separate owner approval.",
                        "Use qualified sample inspection and retain approved reference sample only after acceptance."],
        "acceptance_status":"PENDING_QUALIFIED_INSPECTION","sample_result":None}))
    checks=[]
    for p in proposals:
        plan=p["validation_plan"]
        checks.append(_qc_check(plan["primary_metric"],plan["directional_target"],plan["protocol"],p["proposal_id"],p["evidence"]))
        for s in plan["strength_checks"]:
            checks.append(_qc_check(s["metric"],s["target"],"Use approved equivalent-use blinded feature evaluation after safety review.",p["proposal_id"],s["evidence"]))
    checks.extend([
        _qc_check("material identity and traceability documentation","Match qualified approved material specification","Review bills of material, batch records and appropriate qualified laboratory evidence"),
        _qc_check("dimensions and tolerances","Conform to approved drawing and verified tolerance limits","Measure representative samples against approved drawing; establish sampling plan first"),
        _qc_check("packaging damage fraction","No higher than approved baseline","Qualified matched transport simulation; establish limits before testing"),
        _qc_check("successful undamaged opening and product retrieval proportion","No worse than approved baseline","Approved unboxing evaluation with verified package"),
        _qc_check("product information and label conformity","Match approved product-specific information","Qualified label review against approved artwork and actual product"),
        _qc_check("batch traceability and change control","Traceable approved product version","Review receiving records and change control before release"),
    ])
    documents.append(_doc("QUALITY_CONTROL_AND_TEST_PLAN",spec_id,{
        "checks":checks,"inspection_stages":["pre-production review","qualified sample inspection","in-process review","pre-shipment review","receiving inspection"],
        "sampling_plan":None,"numeric_acceptance_limits":None,"approved_test_protocol":None,"reference_sample_id":None,
        "release_status":"NOT_AUTHORIZED","failure_action":"Quarantine affected samples or batches and investigate; do not approve release on unresolved safety or quality failures."}))
    documents.append(_doc("BRANDING_AND_PACKAGING_BRIEF",spec_id,{
        "source_branding_brief_id":b["brief_id"],"positioning":b["positioning"],"brand_identity":b["brand_identity"],
        "packaging":b["packaging"],"product_information_and_labelling":b["product_information_and_labelling"],
        "environmental_performance":b["environmental_performance"],"approved_artwork":None,
        "print_release_authorized":False}))
    documents.append(_doc("COMMERCIAL_LAUNCH_PLAN",spec_id,{
        "marketplace":"UK","strategy_status":"PENDING_REAL_COMPARISON_OF_BRANDED_RESELLING_GENERIC_PRIVATE_LABEL",
        "channels":[{"channel":"FBA","status":"PENDING_EVIDENCE","required":"Verify actual eligibility, inbound/storage/fulfilment fees, returns, packaging and inventory requirements."},
                    {"channel":"FBM","status":"PENDING_EVIDENCE","required":"Verify shipping, customer service, delivery, return handling, stock and costs."}],
        "selected_channel":None,"selected_supplier":None,"listing_title":None,"listing_price_gbp":None,
        "inventory_quantity":None,"actual_demand":None,"actual_profit":None,"launch_date":None,
        "budget":result["budget"],"stages":result["launch_stages"],"approval_keys":list(APPROVALS),
        "replenishment":"Establish actual sell-through, lead time, payment timing, reorder threshold and capital reserve before replenishment.",
        "status":"BLOCKED_NOT_AUTHORIZED"}))
    result["documents"]=documents
    result["post_launch_handoff"]={"product_version_id":spec_id,"specification_sha256":spec_hash,"actual_asin":None,
        "actual_sku":None,"actual_batch_id":None,"release_timestamp":None,"status":"PENDING_ACTUAL_RELEASE",
        "required_observation_fields":["verified product version","batch or lot where known","marketplace","period",
            "units sold","units returned","return reasons where known","authorized feedback source","rating or topic coverage","actual receipts and costs"],
        "comparison_rule":"Preserve denominators, sales mix, seasonality and sample size; no unsupported causal claims."}
    return result

def demo():
    products,rows=demo_inputs()
    scenario=demo_scenario(build_brief(products,rows,NOW,START,END))
    e=assess(products,rows,NOW,START,END,scenario)
    r=prepare_launch(products,rows,NOW,START,END,scenario,demo_directory(e))
    assert len(r["documents"])==6 and r["launch_status"]=="BLOCKED_NOT_AUTHORIZED"
    return r

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True)
    a=p.parse_args()
    Path(a.output).write_text(json.dumps(demo(),indent=2,allow_nan=False)+"\n")
    print("OFFLINE_MANUFACTURING_LAUNCH_READY")
