"""Offline branding and packaging brief generator. Drafts only; no external actions."""
import argparse
import hashlib
import json
from pathlib import Path

from phase52_architecture import canonical
from phase55_competitor_gap import demo_inputs, NOW, START, END
from phase56_innovation import recommend

BRIEF_VERSION = "5.7.1"
BRANDING_THEMES = {"BRANDING", "DESIGN"}
PACKAGING_THEMES = {"PACKAGING", "SUSTAINABILITY"}
COST_ITEMS = (
    "brand_identity_design", "trademark_and_design_review", "artwork_and_print_setup",
    "packaging_material_per_unit", "printing_per_unit", "protective_insert_per_unit",
    "labelling_per_unit", "assembly_per_unit", "packaging_testing",
    "freight_and_storage_change", "disposal_and_compliance",
)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def _proposal_ref(p):
    return {"proposal_id": p["proposal_id"], "topic": p["topic"], "theme": p["theme"],
            "evidence": p["evidence"], "retained_strengths": p["retained_strengths"],
            "proposed_change": p["proposed_change"], "mixed_signals": p["mixed_signals"]}

def _investigation_ref(p):
    return {"topic": p["topic"], "evidence": p["evidence"], "reasons": p["reasons"],
            "status": "INVESTIGATION_ONLY"}

def _visual_options():
    # Original illustrative design directions, not inferred taste, validated brand
    # identities, artwork, available marks or approved packaging specifications.
    return [
        {"concept_id": "UTILITY-01", "direction": "Quiet utility", "basis": "EXPLORATORY_DESIGN_CHOICE",
         "positioning_hypothesis": "Clear everyday use and straightforward product information",
         "logo_direction": "Independently draw a restrained wordmark after name clearance.",
         "palette": [{"role":"background","hex":"#F5F1E8"},{"role":"primary_text","hex":"#243B35"},{"role":"accent","hex":"#9A5937"}],
         "typography": "Legible humanist sans serif; heavier titles, regular body; confirm font rights.",
         "layout": "Simple information hierarchy, concise instructions, actual product image only after prototype verification.",
         "validation": "Compare comprehension, legibility and blinded preference against the alternative."},
        {"concept_id": "CLARITY-02", "direction": "Practical contrast", "basis": "EXPLORATORY_DESIGN_CHOICE",
         "positioning_hypothesis": "Functional presentation with easy-to-find product details",
         "logo_direction": "Independently draw a compact typographic mark; avoid lookalikes and protected symbols.",
         "palette": [{"role":"background","hex":"#F7F9FA"},{"role":"primary_text","hex":"#243249"},{"role":"accent","hex":"#91723B"}],
         "typography": "Legible geometric sans serif with clear numerals; confirm font rights.",
         "layout": "Distinct information panels, actual verified dimensions and intended usage; no unverified benefit badges.",
         "validation": "Compare comprehension, legibility and blinded preference against the alternative."},
    ]

def build_brief(products, rows, now, period_start, period_end):
    # Recompute phase 5.6 and all upstream validation; never accept edited reports.
    innovation = recommend(products, rows, now, period_start, period_end)
    proposals = innovation["proposals"]
    evidence_digest = digest(innovation)
    blocked = []
    if innovation["coverage"]["aggregate_topic"]["gate"] != "PROVISIONAL_SYNTHETIC_COVERAGE_MET":
        blocked.append("COHORT_COVERAGE_PENDING")
    if innovation["safety_context_review"]:
        blocked.append("SAFETY_CONTEXT_REVIEW_REQUIRED")
    if not proposals:
        blocked.append("NO_PROVISIONAL_INNOVATION_CONCEPT")
    result = {
        "status": "OFFLINE_BRANDING_PACKAGING_READY", "brief_version": BRIEF_VERSION,
        "evidence_kind": "SIMULATED", "marketplace": innovation["marketplace"],
        "comparison_group": innovation["comparison_group"], "comparison_period": innovation["comparison_period"],
        "phase56_report_sha256": evidence_digest,
        "coverage": innovation["coverage"], "independent_evaluation": innovation["independent_evaluation"],
        "brief_status": "PENDING_EVIDENCE" if blocked else "PROVISIONAL_DRAFT_ONLY",
        "blockers": blocked, "brief": None,
        "investigations": [_investigation_ref(p) for p in innovation["investigations"]],
        "safety_context_review": innovation["safety_context_review"],
        "brand_name": None, "commercial_eligible": False, "actual_reviews": None,
        "provider_requests": 0, "production_writes": 0, "emails_sent": 0, "authorized_spend_eur": 0,
        "live_enabled": False, "production_ready": False, "prototype_authorized": False,
        "artwork_approved": False, "manufacturing_authorized": False, "purchases_enabled": False}
    if blocked:
        return result

    refs = [_proposal_ref(p) for p in proposals]
    branding = [p for p in refs if p["theme"] in BRANDING_THEMES]
    packaging = [p for p in refs if p["theme"] in PACKAGING_THEMES]
    # Deduplicate retained features and preserve provenance.
    retained = {}
    for p in refs:
        for s in p["retained_strengths"]:
            retained[digest(s)] = s
    strengths = sorted(retained.values(), key=lambda s: (s["topic"],digest(s)))

    # Packaging damage in an isolated signal is an investigation; neither an
    # automatic material change nor a claim that the current package is defective.
    open_packaging = [p for p in result["investigations"] if p["topic"] in ("packaging damage","excessive packaging")]
    brief = {
        "brief_id": "B57-" + digest({"version":BRIEF_VERSION,"innovation_sha256":evidence_digest})[:24],
        "status":"PROVISIONAL_DRAFT_ONLY", "source_proposals": refs, "retained_strengths": strengths,
        "positioning": {
            "audience_hypothesis":"Intended users of the declared equivalent-use product cohort; segment to verify",
            "message_direction":"Explain verified functionality and preserve valued features; communicate an improvement only after validation.",
            "potential_differentiators":[{"topic":p["topic"],"direction":p["proposed_change"],"proposal_id":p["proposal_id"],"claim_status":"UNVERIFIED_DO_NOT_PUBLISH"} for p in refs],
            "customer_preference_proven":False, "willingness_to_pay":None, "market_position_verified":False},
        "brand_identity":{
            "name_status":"PENDING_OWNER_SELECTION_AND_CLEARANCE", "name":None,
            "logo_artwork":None, "font_files":None, "design_options":_visual_options(),
            "evidence_status":"PROVISIONAL_RECURRING_SIGNAL" if branding else "NO_RECURRING_BRANDING_SIGNAL_ESTABLISHED",
            "targeted_improvements":branding, "palette_preference_verified":False,
            "legal_clearance_status":"PENDING_QUALIFIED_REVIEW",
            "requirements":["No copied competitor name, logo, lookalike or distinctive packaging identity",
                            "Check proposed name, marks, artwork and font licences before use",
                            "Assess actual printed legibility; do not rely on screen colours alone"]},
        "packaging":{
            "evidence_status":"PROVISIONAL_RECURRING_SIGNAL" if packaging else "NO_RECURRING_PACKAGING_SIGNAL_ESTABLISHED",
            "targeted_improvements":packaging, "unresolved_feedback":open_packaging,
            "baseline_package_specification":None, "selected_material":None, "dimensions_mm":None,
            "options":[
                {"option_id":"BASELINE", "direction":"Benchmark verified existing protection requirements and packaging specifications.",
                 "basis":"BASELINE_NOT_YET_OBSERVED","material":None,"cost_eur_per_unit":None},
                {"option_id":"RIGHT_SIZE", "direction":"Explore a right-sized package with appropriate restraint after dimensions and vulnerability are verified.",
                 "basis":"EXPLORATORY_NOT_SELECTED","material_candidates":["paperboard if suitable","alternative protective material if required"],
                 "material":None,"cost_eur_per_unit":None},
            ],
            "durability_plan":{"metric":"damaged units / tested packages under matched approved transport simulation",
                               "target_direction":"no higher damage fraction than verified baseline; investigate reduction if causal evidence supports it",
                               "threshold":None,"sample_size":None,"results":None,
                               "requirements":"Qualified protocol reflecting intended product, transport and storage conditions; verify any packaging-versus-delivery cause."},
            "unboxing":{"draft_sequence":["Identify actual item and verified usage","Open using clearly marked opening method","Remove protection without avoidable damage","Locate approved information and disposal guidance"],
                        "test_metric":"successful undamaged opening and product retrieval proportion",
                        "target_direction":"no lower success than verified baseline","results":None,
                        "customer_satisfaction_verified":False},
            "gift_suitability":{"status":"PENDING_SEGMENT_AND_PREFERENCE_EVIDENCE","verified":None,
                               "test":"If intended as a gift, evaluate presentation and willingness to pay with target users."}},
        "product_information_and_labelling":{
            "artwork_status":"DRAFT_CHECKLIST_ONLY","approved_print_text":None,
            "fields":[{"field":x,"value":None,"status":"VERIFY_APPLICABILITY_AND_CONTENT"} for x in (
                "brand name","product name and identifier","quantity or dimensions as applicable",
                "verified materials and intended use","instructions and care","warnings and limitations",
                "responsible business identity and contact","batch or traceability identifiers",
                "country of origin if applicable","disposal or recycling guidance if verified","required market-specific marks if applicable")],
            "review":"Qualified market- and category-specific review of applicable labelling, instructions, marks, safety and claims before printing or listing.",
            "claims_status":"NO_APPROVED_CLAIMS","approved_claims":[]},
        "environmental_performance":{
            "status":"PENDING_MEASUREMENT_AND_VERIFICATION", "metrics":[
                {"metric":"packaging mass per protected unit","baseline":None,"candidate":None,"target":"lower only if protection is maintained"},
                {"metric":"matched transport damage fraction","baseline":None,"candidate":None,"target":"no increase"},
                {"metric":"material composition and end-of-life route","baseline":None,"candidate":None,"target":"document local evidence before any claim"}],
            "verified_recyclability":None,"verified_recycled_content":None,"environmental_benefit":None,
            "approved_environmental_claims":[]},
        "economics_handoff":{
            "status":"PENDING_PHASE_5_8", "currency":"EUR",
            "cost_items":[{"item":x,"baseline_eur":None,"candidate_eur":None,"basis":"UNQUOTED"} for x in COST_ITEMS],
            "budget_limit_eur":None,"incremental_landed_cost_eur":None,"price_premium_eur":None,
            "return_reduction":None,"profit_uplift_eur":None,"moq":None,"quote_expiry":None,
            "constraints":"Protect capital reserve and compare reselling, generic and private-label economics; no price premium or return improvement assumed."},
        "approvals":{
            "owner_brand_choice":"PENDING","ip_and_font_clearance":"PENDING","product_safety":"PENDING",
            "label_review":"PENDING","package_test":"PENDING","environmental_claim_review":"PENDING",
            "cost_feasibility":"PENDING","actual_customer_evidence":"PENDING","print_release":"NOT_AUTHORIZED"},
        "next_action":"Obtain lawful customer evidence, verify intended use and baseline specifications, validate designs and costs before owner approval."}
    result["brief"] = brief
    return result

def demo():
    products, rows = demo_inputs()
    r = build_brief(products, rows, NOW, START, END)
    assert r["brief_status"] == "PROVISIONAL_DRAFT_ONLY"
    assert len(r["brief"]["brand_identity"]["design_options"]) == 2
    assert not r["brief"]["packaging"]["targeted_improvements"]
    return r

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", required=True)
    args = p.parse_args()
    r = demo()
    Path(args.output).write_text(json.dumps(r, indent=2, allow_nan=False) + "\n")
    print(r["status"])
