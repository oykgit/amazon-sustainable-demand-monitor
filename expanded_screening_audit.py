"""Non-identifying diagnostic counts, derived only from currently authorized evidence."""
from collections import Counter

LABELS = {
    "MISSING_PRODUCT": "Product details missing",
    "IDENTITY_HOLD": "Marketplace or product identity mismatch",
    "ADULT_STATUS_HOLD": "Adult-status evidence missing or ineligible",
    "VARIANT_OR_REDIRECT_HOLD": "Variant or redirect requires review",
    "RISK_HOLD": "Excluded use or risk marker",
    "METADATA_HOLD": "Required catalogue metadata unavailable",
    "FAMILY_HOLD": "Product did not match research family",
    "CATEGORY_REVIEW_HOLD": "Category or intended use needs review",
    "MATERIAL_OR_USE_REVIEW_HOLD": "Material or safety review required",
    "DEMAND_PROXY_HOLD": "Insufficient 12-month coverage or rank signals",
    "PRICE_OR_COMPETITION_HOLD": "Price range or offer data outside screen",
    "HISTORY_OR_REFERENCE_HOLD": "History missing, stale or not comparable",
    "PRELIMINARY_DEMAND_REVIEW": "Preliminary demand review passed",
}

def counts(rows):
    if not isinstance(rows, list) or len(rows) > 490:
        raise ValueError("AUDIT_ROWS")
    result = Counter()
    for row in rows:
        if not isinstance(row, dict) or row.get("result_code") not in LABELS:
            raise ValueError("AUDIT_CODE")
        result[row["result_code"]] += 1
    return dict(result)

def validate_daily(audit, screened, preliminary):
    if (type(audit) is not dict or set(audit) - LABELS.keys()
            or any(type(n) is not int or not 1 <= n <= 70 for n in audit.values())
            or sum(audit.values()) != screened
            or audit.get("PRELIMINARY_DEMAND_REVIEW", 0) != preliminary):
        raise ValueError("AUDIT_COUNTS")
    return audit

def visible_audit(rows):
    """Call only on results returned by the existing restricted dashboard."""
    return [{"Reason": LABELS[k], "Count": v}
            for k, v in sorted(counts(rows).items(), key=lambda p: (-p[1], p[0]))]
