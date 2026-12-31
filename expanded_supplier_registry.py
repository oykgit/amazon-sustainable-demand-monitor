"""Supplier evidence register, not a supplier approval or recommendation.
Dates are verification dates, not a live attestation. No private data.
"""
from datetime import date

SOURCES = (
    dict(name="Something Different Wholesale", region="UK", access="Public feed contract verified", company="05279035", checked="2026-12-31", active=True, intended="Exact GTIN catalogue leads"),
    dict(name="Puckator", region="UK", access="Authenticated catalogue contract observed 2026-12-31; automation separately gated", company="03413131", checked="2026-12-31", active=True, intended="Exact GTIN catalogue leads"),
    dict(name="CJdropshipping", region="China / marketplace", access="Documented API; account authorization required", company=None, checked=None, active=None, intended="Generic/private-label sourcing leads only"),
    dict(name="Hill Interiors", region="UK", access="Trade account and feed permission required", company=None, checked=None, active=None, intended="Homeware sourcing leads"),
    dict(name="Copdock Mill", region="UK", access="Trade pricing permission required", company=None, checked=None, active=None, intended="Non-ingestible pet supplies only"),
)

def evaluate(source, today=None):
    today = today or date.today()
    checked = source.get("checked")
    age = (today - date.fromisoformat(checked)).days if checked else None
    status = "UNVERIFIED"
    if age is not None and 0 <= age <= 30:
        status = "ACTIVE_REGISTRATION_CHECKED" if source.get("active") is True else "REGISTRATION_HOLD"
    elif checked:
        status = "REGISTRATION_CHECK_STALE"
    return {
        "Supplier": source["name"], "Region": source["region"], "Feed access": source["access"],
        "Company registration": status, "Checked": checked or "Not checked",
        "Use": source["intended"], "Delivery/quality track record": "Not verified",
        "Invoice and marketplace rights": "Not verified",
        "Reliability": "NOT_ESTABLISHED",
    }

def registry(today=None):
    return [evaluate(source, today) for source in SOURCES]
