"""Stage 1 offline, same-response recovery only.

No transport, database, supplier, or e-mail access. The production screen is
authoritative; even a resolved child is a research lead, not a demand pass.
Only bounded classifications are returned; no provider identifiers or payloads.
"""
from collections import Counter
from broad_discovery_plan import ASIN
from expanded_discovery_screen import FAMILIES, screen, identity_code
from expanded_variant_review import review
from stage5o_product_discovery import integer
from stage5p_operations import historical_screen

BASE_ROUTES = {
    "PRELIMINARY_DEMAND_REVIEW": "EXISTING_PRELIMINARY",
    "RISK_HOLD": "POLICY_EXCLUSION",
    "ADULT_STATUS_HOLD": "POLICY_OR_IDENTITY_HOLD",
    "FAMILY_HOLD": "FAMILY_RELEVANCE_HOLD",
    "CATEGORY_REVIEW_HOLD": "CATEGORY_EVIDENCE_REQUIRED",
    "MATERIAL_OR_USE_REVIEW_HOLD": "MATERIAL_SAFETY_EVIDENCE_REQUIRED",
    "MISSING_PRODUCT": "PRODUCT_DETAILS_REQUIRED",
    "IDENTITY_HOLD": "IDENTITY_EVIDENCE_REQUIRED",
    "METADATA_HOLD": "CATALOGUE_METADATA_REQUIRED",
    "HISTORY_OR_REFERENCE_HOLD": "COMPARABLE_HISTORY_REQUIRED",
    "DEMAND_PROXY_HOLD": "DEMAND_EVIDENCE_INSUFFICIENT",
    "PRICE_OR_COMPETITION_HOLD": "PRICE_OR_OFFER_EVIDENCE_REQUIRED",
}
REVIEW_ROUTES = {
    **BASE_ROUTES,
    "PARENT_REDIRECT_OR_IDENTITY_HOLD": "CHILD_IDENTITY_EVIDENCE_REQUIRED",
    "VARIANT_METADATA_HOLD": "VARIANT_ATTRIBUTES_REQUIRED",
    "VARIANT_HISTORY_HOLD": "VARIANT_HISTORY_REQUIRED",
    "VARIANT_PARENT_CHANGE_OR_HISTORY_HOLD": "VARIANT_PARENT_HISTORY_REQUIRED",
    "VARIANT_MONTHLY_SOLD_EVIDENCE_HOLD": "VARIANT_INDEPENDENT_DEMAND_REQUIRED",
}
MAX_BATCH = 70

def result(base, route, reason):
    return {"baseline": base, "route": route, "reason": reason}

def valid_asin(value):
    return isinstance(value, str) and ASIN.fullmatch(value) is not None

def assess(product, family, now):
    if not isinstance(family, str) or family not in FAMILIES or not integer(now,365*1440):
        raise ValueError("RECOVERY_INPUT")
    base = screen(product, family, now)["result_code"]
    if base != "VARIANT_OR_REDIRECT_HOLD":
        return result(base, BASE_ROUTES[base], base)
    # A redirect is not a match. Never follow it or substitute its parent.
    if product.get("isRedirectASIN") is not False:
        return result(base, "REDIRECT_EVIDENCE_REQUIRED", "REDIRECT_NOT_EXPLICITLY_FALSE")
    asin, parent = product.get("asin"), product.get("parentAsin")
    if not valid_asin(parent) or parent == asin:
        return result(base, "CHILD_IDENTITY_EVIDENCE_REQUIRED", "PARENT_OR_CHILD_UNRESOLVED")
    variants = product.get("variations")
    if not isinstance(variants, list) or not 1 <= len(variants) <= 4000:
        return result(base, "VARIANT_ATTRIBUTES_REQUIRED", "VARIANT_LIST_INVALID")
    ids = [v.get("asin") if isinstance(v, dict) else None for v in variants]
    if (not all(valid_asin(x) for x in ids) or len(set(ids)) != len(ids)
            or parent in ids or asin not in ids):
        return result(base, "VARIANT_ATTRIBUTES_REQUIRED", "VARIANT_MEMBERSHIP_UNRESOLVED")
    child = variants[ids.index(asin)]
    attrs = child.get("attributes")
    if not isinstance(attrs, list) or not 1 <= len(attrs) <= 20:
        return result(base, "VARIANT_ATTRIBUTES_REQUIRED", "VARIANT_ATTRIBUTES_INVALID")
    seen=set()
    extra=[]
    for a in attrs:
        if not isinstance(a,dict):
            return result(base, "VARIANT_ATTRIBUTES_REQUIRED", "VARIANT_ATTRIBUTES_INVALID")
        d,v=a.get("dimension"),a.get("value")
        if (not isinstance(d,str) or not isinstance(v,str) or not d.strip() or not v.strip()
                or len(d)>200 or len(v)>500 or d.strip().casefold() in seen):
            return result(base, "VARIANT_ATTRIBUTES_REQUIRED", "VARIANT_ATTRIBUTES_INVALID")
        seen.add(d.strip().casefold())
        extra.append(d+" "+v)
    features=product.get("features")
    if not isinstance(features,list) or not 1<=len(features)<=100-len(extra):
        return result(base, "CATALOGUE_METADATA_REQUIRED", "FEATURES_MISSING_OR_OVERSIZED")
    # Reapply ALL existing safety, risk, root and family rules; also inspect
    # matched child's attributes, which can contradict otherwise benign title.
    enriched={**product,"features":[*features,*extra]}
    independent={**enriched,"parentAsin":None,"variations":None}
    risk=identity_code(independent,family)
    if risk:
        return result(base, BASE_ROUTES.get(risk,"IDENTITY_EVIDENCE_REQUIRED"),risk)
    outcome=review(enriched,family,now)
    if outcome!="VARIANT_SPECIFIC_DEMAND_REVIEW_REQUIRED":
        return result(base, REVIEW_ROUTES.get(outcome,"VARIANT_HISTORY_REQUIRED"),outcome)
    # Do NOT use parent/listing rank as proof of individual sales.
    # Require the established price/rank screen as a separate corroboration;
    # the variant-specific field contract is still unverified in production.
    corroboration=historical_screen(independent,family,now)["result_code"]
    if corroboration!="PRELIMINARY_DEMAND_REVIEW":
        return result(base, BASE_ROUTES[corroboration], corroboration)
    return result(base,"CHILD_RESEARCH_LEAD","VARIANT_HISTORY_AND_PRICE_RANK_REVIEW_READY")

def audit_batch(items, now):
    """Count bounded outcomes for one day; inputs stay in caller memory.
    No IDs, attributes, prices or provider data in the returned aggregate.
    """
    if not isinstance(items,list) or len(items)>MAX_BATCH or not integer(now,365*1440):
        raise ValueError("RECOVERY_BATCH")
    baseline, routes, reasons = Counter(), Counter(), Counter()
    seen=set()
    for entry in items:
        if not isinstance(entry,tuple) or len(entry)!=2:
            raise ValueError("RECOVERY_ENTRY")
        product,family=entry
        if isinstance(product,dict) and valid_asin(product.get("asin")):
            key=product["asin"]
            if key in seen: raise ValueError("RECOVERY_DUPLICATE")
            seen.add(key)
        finding=assess(product,family,now)
        baseline[finding["baseline"]]+=1
        routes[finding["route"]]+=1
        reasons[finding["reason"]]+=1
    return {"screened":len(items),"baseline":dict(baseline),"routes":dict(routes),
            "reasons":dict(reasons),"additional_preliminary_passes":0,
            "provider_requests":0,"tokens":0}
