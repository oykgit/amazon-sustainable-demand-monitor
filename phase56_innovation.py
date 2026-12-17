"""Offline, evidence-linked innovation hypotheses. No implementation or purchase authority."""
import argparse
import hashlib
import json
from pathlib import Path

from phase52_architecture import canonical
from phase55_competitor_gap import compare, demo_inputs, NOW, START, END

# Explicit exact-topic rules: avoid inferring specific defects from broad labels.
# Every intervention is a hypothesis subject to identity, cause, material, safety,
# fit, cost and IP review. Metrics are directional design comparisons, not standards.
RULE_VERSION = "5.6.1"
RULES = {
    "weak handle": ("DURABILITY", "Explore an independently designed load-bearing handle and joint geometry.",
                    "A different load path may reduce stress concentration if structural weakness is confirmed.",
                    "cycles before failure / permanent deformation", "higher cycles; no worse deformation", "Repeated equivalent-use mechanical test on matched baseline and prototype; qualify loads and sample sizes first."),
    "flimsy construction": ("QUALITY", "Explore a more stable construction architecture.",
                    "Improved structural support may limit deformation if the reported issue is confirmed.",
                    "deflection under matched load", "lower deflection", "Matched controlled load test at approved use conditions."),
    "unpleasant smell": ("MATERIALS", "Investigate material formulation, processing and storage controls before selecting alternatives.",
                    "A change to the verified source of odour may reduce perceived odour.",
                    "blinded odour intensity score", "lower score", "Qualified laboratory screening and blinded comparison; never expose participants before safety review."),
    "packaging damage": ("PACKAGING", "Explore an original protective package after distinguishing packing defects from transit damage.",
                    "Better restraint or cushioning may reduce damage if packaging is the cause.",
                    "damaged units / tested packages", "lower fraction", "Matched controlled transit simulation with qualified handling and environmental conditions."),
    "poor grip": ("ERGONOMICS", "Explore an independently designed grip profile or texture.",
                    "A suitable surface and geometry may improve control during intended use.",
                    "task slips / completed tasks", "lower fraction", "Matched usability trials after safety approval."),
    "uncomfortable grip": ("ERGONOMICS", "Explore grip geometry alternatives sized for intended users.",
                    "A suitable contact area may reduce perceived discomfort.",
                    "blinded discomfort score", "lower score", "Approved task-based usability comparison."),
    "hard to clean": ("FUNCTIONALITY", "Explore geometry that simplifies access during cleaning.",
                    "Accessible surfaces may reduce cleaning effort if the reported difficulty is confirmed.",
                    "time to agreed cleanliness endpoint", "lower time", "Matched soiling and cleaning protocol; confirm endpoint and material compatibility."),
    "too small": ("DIMENSIONS", "Investigate an alternative size variant based on the verified use case.",
                    "A correctly sized option may improve task fit for the intended segment.",
                    "successful task completion proportion", "higher proportion", "Matched task test with measured dimensions and a defined user segment."),
    "too large": ("DIMENSIONS", "Investigate a compact variant based on the verified use case.",
                    "A correctly sized option may improve fit for the intended segment.",
                    "successful task completion proportion", "higher proportion", "Matched task test with measured dimensions and a defined user segment."),
    "poor appearance": ("DESIGN", "Explore original appearance concepts without copying competitors.",
                    "A differentiated visual treatment may better match observed preferences.",
                    "blinded preference proportion", "higher proportion", "Compare original concepts without identifying competing brands."),
    "poor branding": ("BRANDING", "Explore original positioning and visual identity in Phase 5.7.",
                    "Clear and distinctive communication may help if presentation is the verified concern.",
                    "correct product-purpose comprehension proportion", "higher proportion", "Blinded concept test with original designs and clear claims."),
    "unclear instructions": ("INSTRUCTIONS", "Explore original, task-tested instructions and diagrams.",
                    "Clearer instructions may reduce task errors if guidance is the verified issue.",
                    "task errors / attempts", "lower fraction", "Approved usability test with independently drafted instructions."),
    "excessive packaging": ("SUSTAINABILITY", "Investigate reducing packaging material while retaining required protection.",
                    "A right-sized package may reduce material use without increasing damage.",
                    "package mass per protected unit", "lower mass; no worse damage fraction", "Measure mass and matched transit-test outcomes; no environmental claim without supporting assessment."),
    "overpriced": ("VALUE", "Investigate cost and perceived value before changing the product.",
                    "A verified cost or value mismatch may be addressable by a better cost structure.",
                    "total landed cost per equivalent unit", "lower cost; no worse verified performance", "Comparable documented quotations and controlled performance checks; price sensitivity remains unknown."),
}

def _digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()

def _refs(topic):
    return [dict(e, topic=topic["theme"], provider_sentiment=topic["provider_sentiment"])
            for e in topic["evidence"]]

def recommend(products, rows, now, period_start, period_end):
    # Recompute phase 5.5 from original validated evidence. No arbitrary report
    # ingestion, caller-provided classifications or commercial override.
    gap = compare(products, rows, now, period_start, period_end)
    agg = gap["aggregate_only"]
    covered = agg["coverage"]["gate"] == "PROVISIONAL_SYNTHETIC_COVERAGE_MET"
    safety = gap["safety_context_review"]
    topics = agg["exact_provider_topics"]
    positive = [
        {"topic": q["theme"], "product_count": q["product_count"], "brand_count": q["brand_count"],
         "classification": q["classification"], "evidence": _refs(q),
         "status": "STRENGTH_TO_VERIFY_NOT_CONFIRMED"}
        for q in topics if q["provider_sentiment"] == "POSITIVE"
    ]
    retain = [q for q in positive if q["classification"] == "RECURRING_PROVISIONAL" and q["brand_count"] >= 2]
    proposals, investigations = [], []
    for q in topics:
        if q["provider_sentiment"] != "NEGATIVE":
            continue
        topic = q["theme"]
        base = {"topic": topic, "products": q["products"], "brands": q["brands"],
                "product_count": q["product_count"], "brand_count": q["brand_count"],
                "evidence": _refs(q), "complaint_rate": None, "severity": None,
                "confirmed_root_cause": None}
        reasons = []
        if not covered: reasons.append("COHORT_COVERAGE_PENDING")
        if q["product_count"] < 2: reasons.append("ISOLATED_SIGNAL")
        if q["brand_count"] < 2: reasons.append("CROSS_BRAND_RECURRENCE_PENDING")
        if topic not in RULES: reasons.append("NO_SPECIFIC_VALIDATED_RULE")
        if not retain: reasons.append("RETAINED_STRENGTH_EVIDENCE_PENDING")
        if safety: reasons.append("SAFETY_CONTEXT_REVIEW_REQUIRED")
        # No product innovation proposal for unverified isolated, ambiguous,
        # unsupported, or safety-blocked signals. Investigate these explicitly.
        if reasons:
            investigations.append(dict(base, status="INVESTIGATION_ONLY", reasons=reasons,
                                       next_action="Verify scope, cause, source coverage and product specifications; do not infer missing features."))
            continue
        theme, change, mechanism, metric, target, protocol = RULES[topic]
        pos_same = [x for x in agg["mixed_signals"] if x["theme"] == theme]
        candidate = dict(base, rule_version=RULE_VERSION, theme=theme,
                         status="PROVISIONAL_SYNTHETIC_CONCEPT_ONLY",
                         proposed_change=change, mechanism_hypothesis=mechanism,
                         intended_benefit="Hypothesized improvement in measured performance or value; not established.",
                         retained_strengths=retain,
                         other_positive_signals=positive,
                         mixed_signals=pos_same,
                         validation_plan={
                             "primary_metric": metric, "directional_target": target,
                             "protocol": protocol,
                             "baseline": "Equivalent-use reference, verified before any test",
                             "acceptance_threshold": None, "sample_size": None,
                             "threshold_status": "PENDING_ENGINEERING_AND_SAFETY_APPROVAL",
                             "strength_checks": [{"topic": x["topic"], "metric": "proportion of approved blinded evaluation participants accepting feature performance",
                                                   "target": "no lower than matched baseline; predefined non-inferiority margin pending",
                                                   "evidence": x["evidence"]} for x in retain],
                             "results": None},
                         ip_review={"status": "PENDING", "requirements": ["Independent design", "Check patent, design and trademark constraints with qualified reviewer", "No copying competitor identity or protected geometry"]},
                         safety_review={"status": "PENDING", "requirements": ["Verify category, intended use and foreseeable misuse", "Qualified assessment of applicable UK product/material/label rules before prototyping", "For food-contact use, assess material suitability and relevant testing before exposure"]},
                         economics={"status": "PENDING_PHASE_5_8", "incremental_cost_eur": None, "price_premium_eur": None,
                                    "return_reduction": None, "profit_uplift_eur": None, "willingness_to_pay": None,
                                    "manufacturing_feasibility": None},
                         next_action="Investigate product-specific cause and feasibility; approve test design before any prototype activity.",
                         prototype_authorized=False, commercial_eligible=False)
        candidate["proposal_id"] = "P56-" + _digest({"version": RULE_VERSION, "cohort": gap["comparison_group"], "topic": topic, "evidence": base["evidence"], "strengths": retain})[:24]
        proposals.append(candidate)
    proposals.sort(key=lambda x: (-x["brand_count"], -x["product_count"], x["topic"]))
    for i, p in enumerate(proposals, 1):
        p["research_priority"] = i
    return {"status": "OFFLINE_PRODUCT_INNOVATION_READY", "rule_version": RULE_VERSION,
            "evidence_kind": "SIMULATED", "marketplace": gap["marketplace"],
            "comparison_group": gap["comparison_group"], "comparison_period": gap["comparison_period"],
            "phase55_report_sha256": _digest(gap),
            "coverage": {"aggregate_topic": agg["coverage"], "individual_review": gap["individual_reviews"]["coverage"]},
            "priority_basis": "Distinct brand and product recurrence of exact negative topics; not commercial value or complaint prevalence",
            "proposals": proposals, "investigations": investigations, "positive_signals": positive,
            "safety_context_review": safety, "missing_feature_status": gap["missing_feature_status"],
            "verified_missing_features": None, "unmet_needs": None, "actual_reviews": None,
            "independent_evaluation": gap["independent_evaluation"],
            "individual_review_aspect_polarity": "NOT_ESTABLISHED_NO_PROPOSALS_FROM_STAR_PROXY",
            "provider_requests": 0, "production_writes": 0, "authorized_spend_eur": 0,
            "live_enabled": False, "production_ready": False, "prototype_authorized": False,
            "purchases_enabled": False, "commercial_eligible": False}

def demo():
    products, rows = demo_inputs()
    result = recommend(products, rows, NOW, START, END)
    assert len(result["proposals"]) == 1
    assert result["proposals"][0]["topic"] == "weak handle"
    assert len(result["investigations"]) == 2
    return result

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", required=True)
    args = p.parse_args()
    result = demo()
    Path(args.output).write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(result["status"])
