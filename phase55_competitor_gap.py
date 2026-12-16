"""Offline competitor-gap analysis of Phase 5.2 evidence via Phase 5.4.

No provider access, external actions, production writes or purchasing.
All outputs are synthetic hypotheses, not validated commercial intelligence.
"""
import argparse
from collections import Counter, defaultdict

import json
from pathlib import Path
import re

from phase52_architecture import stamp, validate
from phase53_acquisition import fixture, request, map_topics
from phase54_sentiment import analyse

MIN_PRODUCTS = 3
MIN_BRANDS = 2
MIN_REVIEWS = 30
NOW = "2026-12-16T12:00:00Z"
START = "2026-06-15T00:00:00Z"
END = "2026-12-15T00:00:00Z"


def _label(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .&/-]{0,79}", value):
        raise ValueError("invalid cohort metadata")
    return " ".join(value.casefold().split())


def compare(products, rows, now, period_start, period_end):
    """Compare one declared equivalent-use UK cohort in one exact time window.

    Product metadata is fixture-only: no real comparability/brand verification.
    Accept original validated rows, not caller-supplied derived findings.
    """
    t, start, end = map(stamp, (now, period_start, period_end))
    if not start < end <= t:
        raise ValueError("invalid comparison window")
    if not isinstance(products, list) or not 1 <= len(products) <= 100:
        raise ValueError("invalid cohort")
    if not isinstance(rows, list) or len(rows) > 10000:
        raise ValueError("invalid batch")
    cohort = {}
    groups = set()
    for p in products:
        if not isinstance(p, dict) or set(p) != {"asin", "brand", "comparison_group", "variant_verified", "non_ingestible", "evidence_kind", "marketplace"}:
            raise ValueError("invalid product contract")
        asin = p["asin"]
        if not isinstance(asin, str) or not re.fullmatch(r"[A-Z0-9]{10}", asin) or asin in cohort:
            raise ValueError("duplicate or invalid product")
        if p["marketplace"] != "UK" or p["evidence_kind"] != "SIMULATED" or p["variant_verified"] is not True or p["non_ingestible"] is not True:
            raise ValueError("unsafe or unverified cohort")
        brand, group = _label(p["brand"]), _label(p["comparison_group"])
        groups.add(group)
        cohort[asin] = brand
    if len(groups) != 1:
        raise ValueError("non-comparable product groups")

    # Validate all rows, even those which may later be excluded as duplicates.
    seen = {}; unique = []; repeated = 0
    for row in rows:
        v = validate(row, now)
        if row["asin"] not in cohort:
            raise ValueError("evidence outside cohort")
        if (stamp(row["period_start"]), stamp(row["period_end"])) != (start, end):
            raise ValueError("mixed comparison periods")
        if v["identity"] in seen:
            if seen[v["identity"]] != v["digest"]:
                raise ValueError("conflicting evidence")
            repeated += 1
            continue
        seen[v["identity"]] = v["digest"]
        unique.append((v, row))

    # Conservative duplicate policy: exclude all identical normalized text
    # appearing with distinct IDs, including across competing ASINs.
    text_counts = Counter(" ".join(r["payload"]["text"].casefold().split())
                          for _, r in unique if r["kind"] == "INDIVIDUAL_REVIEW")
    kept = []; exclusions = Counter(); review_counts = Counter(); rating_counts = defaultdict(Counter)
    topic_keys = set()
    for _, row in unique:
        asin, p = row["asin"], row["payload"]
        if row["kind"] == "INDIVIDUAL_REVIEW":
            key = " ".join(p["text"].casefold().split())
            if not key or text_counts[key] > 1:
                exclusions[asin] += 1
                continue
            review_counts[asin] += 1
            rating_counts[asin][p["rating"]] += 1
        else:
            key = (asin, row["source"], p["sentiment"], " ".join(p["topic"].casefold().split()))
            if key in topic_keys:
                raise ValueError("duplicate aggregate topic under different IDs")
            topic_keys.add(key)
        kept.append(row)
    findings = analyse(kept, now)["findings"]
    aggregates = defaultdict(list); reviews = defaultdict(list)
    for f in findings:
        (aggregates if f["kind"] == "AGGREGATE_TOPIC" else reviews)[f["asin"]].append(f)

    def coverage(eligible):
        brands = sorted({cohort[a] for a in eligible})
        return {"eligible_products": sorted(eligible), "eligible_product_count": len(eligible),
                "eligible_brand_count": len(brands), "brands": brands,
                "gate": "PROVISIONAL_SYNTHETIC_COVERAGE_MET" if len(eligible) >= MIN_PRODUCTS and len(brands) >= MIN_BRANDS else "PENDING_EVIDENCE"}

    # Aggregate coverage = at least one reported topic with known positive
    # mention count per product; NOT 30 reviews or all-topic/all-star coverage.
    aggregate_eligible = {a for a, fs in aggregates.items() if any(f["mentions"] is not None and f["mentions"] > 0 for f in fs)}
    review_eligible = {a for a in cohort if review_counts[a] >= MIN_REVIEWS}
    ac, rc = coverage(aggregate_eligible), coverage(review_eligible)

    def evidence_ref(f):
        return {k: f[k] for k in ("asin", "kind", "sentiment", "source_id", "source_digest", "period_start", "period_end", "collected", "expires", "mentions", "denominator", "denominator_definition", "cause_hypothesis", "priority")}

    # Theme-level recurrence is broad, while exact normalized provider topic
    # recurrence is separately recorded. Different topics are never summed.
    neg, pos = defaultdict(list), defaultdict(list)
    exact = defaultdict(list)
    for a in sorted(aggregate_eligible):
        for f in aggregates[a]:
            if f["mentions"] is None or f["mentions"] == 0:
                continue
            for label in f["labels"]:
                if label != "UNCLASSIFIED":
                    (neg if f["sentiment"] == "NEGATIVE" else pos)[label].append(f)
            exact[(f["sentiment"], " ".join(f["topic"].casefold().split()))].append(f)

    def describe(label, fs, cov):
        asins = sorted({f["asin"] for f in fs})
        brands = sorted({cohort[a] for a in asins})
        return {"theme": label, "products": asins, "product_count": len(asins), "brands": brands,
                "brand_count": len(brands),
                "classification": ("RECURRING_PROVISIONAL" if len(asins) >= 2 else "ISOLATED_IN_SAMPLE") if cov["gate"] != "PENDING_EVIDENCE" else "PENDING_EVIDENCE",
                "evidence": [evidence_ref(f) for f in fs],
                "complaint_rate": None, "confirmed_severity": None}

    weaknesses = [describe(k, neg[k], ac) for k in sorted(neg)]
    strengths = [describe(k, pos[k], ac) for k in sorted(pos)]
    tensions = [{"theme": k, "negative_products": sorted({f["asin"] for f in neg[k]}),
                 "positive_products": sorted({f["asin"] for f in pos[k]}),
                 "interpretation": "MIXED_TOPIC_SIGNAL_REQUIRES_CONTEXT"} for k in sorted(neg.keys() & pos.keys())]
    exact_topics = [dict(describe(k[1], fs, ac), provider_sentiment=k[0]) for k, fs in sorted(exact.items())]

    # Review stars describe the entire review. Theme x rating counts are
    # co-occurrence only, never aspect-level complaints or preferences.
    assoc = defaultdict(list)
    for a in sorted(review_eligible):
        for f in reviews[a]:
            for label in f["labels"]:
                if label != "UNCLASSIFIED":
                    assoc[label].append(f)
    associations = []
    for label, fs in sorted(assoc.items()):
        d = describe(label, fs, rc)
        d["interpretation"] = "RULE_THEME_AND_WHOLE_REVIEW_STAR_ASSOCIATION_ONLY"
        d["by_product"] = [{"asin": a, "eligible_reviews": review_counts[a],
                            "theme_matches": sum(f["asin"] == a for f in fs),
                            "whole_review_sentiment_proxy": dict(sorted(Counter(f["sentiment"] for f in fs if f["asin"] == a).items()))}
                           for a in sorted({f["asin"] for f in fs})]
        associations.append(d)

    per_product = []
    for a, brand in sorted(cohort.items()):
        per_product.append({"asin": a, "brand": brand, "distinct_eligible_synthetic_reviews": review_counts[a],
                            "excluded_possible_duplicates_or_blank": exclusions[a],
                            "rating_counts": {str(i): rating_counts[a][i] for i in range(1, 6)},
                            "individual_review_gate": "MET_SYNTHETIC" if a in review_eligible else "PENDING_EVIDENCE",
                            "aggregate_topic_records": len(aggregates[a]),
                            "aggregate_topics_unknown_mentions": sum(f["mentions"] is None for f in aggregates[a]),
                            "aggregate_gate": "MET_SYNTHETIC_TOPIC_ONLY" if a in aggregate_eligible else "PENDING_EVIDENCE",
                            "actual_reviews": None, "sampling_scope": "FIXTURE_ONLY", "representativeness": None})
    # Safety flags from all validated findings, even below coverage gate;
    # withheld duplicates are also examined for safety without counting them.
    safety_findings = analyse([r for _, r in unique], now)["findings"]
    safety = [evidence_ref(f) for f in safety_findings if "SAFETY" in f["labels"]]
    return {"status": "OFFLINE_COMPETITOR_GAP_ANALYSIS_READY", "evidence_kind": "SIMULATED",
            "marketplace": "UK", "comparison_group": next(iter(groups)),
            "comparison_period": {"start": start.isoformat(), "end": end.isoformat()},
            "products": per_product, "duplicate_identities_suppressed": repeated,
            "aggregate_only": {"coverage": ac, "coverage_rule": ">=3 products and >=2 brands with at least one known nonzero provider-topic count per product; not review coverage",
                               "weakness_hypotheses": weaknesses, "strengths_to_verify": strengths,
                               "mixed_signals": tensions, "exact_provider_topics": exact_topics},
            "individual_reviews": {"coverage": rc, "coverage_rule": ">=30 distinct eligible review texts per product, >=3 products and >=2 brands",
                                   "theme_rating_associations": associations},
            "safety_context_review": safety,
            "missing_feature_status": "PENDING_VERIFIED_FEATURE_SPECIFICATIONS",
            "verified_missing_features": None, "confirmed_unmet_needs": None,
            "actual_reviews": None, "market_wide_prevalence": None, "complaint_rates": None,
            "trend": None, "confirmed_root_causes": None, "commercial_eligible": False,
            "independent_evaluation": "PENDING_PHASE54_LABELLED_EVALUATION",
            "provider_requests": 0, "production_writes": 0, "authorized_spend_eur": 0,
            "live_enabled": False, "production_ready": False, "purchases_enabled": False}


def demo_inputs():
    products = []; rows = []
    for i, brand in enumerate(("Fixture Alpha", "Fixture Beta", "Fixture Beta"), 1):
        a = f"TEST{i:06d}"
        products.append(dict(asin=a, brand=brand, comparison_group="Silicone spatula equivalent-use fixture",
                             variant_verified=True, non_ingestible=True, evidence_kind="SIMULATED", marketplace="UK"))
        body = json.loads(fixture(a))
        if i == 2:
            body["topics"]["negativeTopics"] = [{"topic": "Weak handle", "asinMetrics": {"numberOfMentions": 7}}]
            body["topics"]["positiveTopics"].append({"topic": "Durable handle", "asinMetrics": {"numberOfMentions": 4}})
        if i == 3:
            body["topics"]["negativeTopics"] = [{"topic": "Unpleasant smell", "asinMetrics": {"numberOfMentions": 3}}]
        rows.extend(map_topics(request(a, True), json.dumps(body).encode(), NOW))
        for j in range(30):
            rows.append(dict(marketplace="UK", asin=a, kind="INDIVIDUAL_REVIEW", source="fixture:phase52",
                             source_id=f"review:{i}:{j}", collected=NOW, expires="2026-12-23T12:00:00Z",
                             period_start=START, period_end=END, evidence_kind="SIMULATED",
                             payload=dict(rating=j % 5 + 1, text=f"Fixture {i} excerpt {j}: comfortable grip and weak handle", language="en")))
    return products, rows


def demo():
    products, rows = demo_inputs()
    report = compare(products, rows, NOW, START, END)
    assert report["individual_reviews"]["coverage"]["eligible_product_count"] == 3
    assert report["aggregate_only"]["coverage"]["eligible_brand_count"] == 2
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = demo()
    Path(args.output).write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(result["status"])
