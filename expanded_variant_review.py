"""Proposed variant-specific shadow review. Not wired to the active campaign.

Keepa monthlySoldHistory is a bracketed, variant-specific metric. Rank can
reflect listing-level demand; do not use it as standalone variant confirmation.
Require 12 independent observation blocks: sparse change-only history is a hold.
"""
from expanded_discovery_screen import identity_code
from stage5o_product_discovery import pairs, integer
from broad_discovery_plan import ASIN

def review(product,family,now):
    if not isinstance(product,dict) or not integer(now,365*1440):
        return "IDENTITY_HOLD"
    asin=product.get("asin"); parent=product.get("parentAsin")
    if (not isinstance(asin,str) or not ASIN.fullmatch(asin) or
        not isinstance(parent,str) or not ASIN.fullmatch(parent) or parent==asin or
        product.get("isRedirectASIN") is not False):
        return "PARENT_REDIRECT_OR_IDENTITY_HOLD"
    # Ensure concrete child identity with matching variation attributes.
    variants=product.get("variations")
    if not isinstance(variants,list) or not 1<=len(variants)<=4000:
        return "VARIANT_METADATA_HOLD"
    matching=[v for v in variants if isinstance(v,dict) and v.get("asin")==asin]
    if len(matching)!=1:
        return "VARIANT_METADATA_HOLD"
    attrs=matching[0].get("attributes")
    if (not isinstance(attrs,list) or not 1<=len(attrs)<=20 or
        any(not isinstance(a,dict) or not isinstance(a.get("dimension"),str)
            or not a["dimension"].strip() or not isinstance(a.get("value"),str)
            or not a["value"].strip() for a in attrs)):
        return "VARIANT_METADATA_HOLD"
    # Reapply ALL existing safety, category, family and identity checks.
    child={**product,"parentAsin":None,"variations":None}
    risk=identity_code(child,family)
    if risk:return risk
    try:
        start=now-365*1440
        if not integer(product.get("trackingSince"),0,start) or not integer(product.get("lastSoldUpdate"),now-3*1440,now+5):
            return "VARIANT_HISTORY_HOLD"
        changes=product.get("parentAsinHistory")
        if changes is not None:
            if not isinstance(changes,list) or len(changes)%2:
                return "VARIANT_HISTORY_HOLD"
            for t,old_parent in zip(changes[::2],changes[1::2]):
                if isinstance(t,str) and t.isascii() and t.isdigit(): t=int(t)
                if not integer(t,0,now+5) or t>=start:
                    return "VARIANT_PARENT_CHANGE_OR_HISTORY_HOLD"
                if old_parent is not None and (not isinstance(old_parent,str) or not ASIN.fullmatch(old_parent)):
                    return "VARIANT_HISTORY_HOLD"
        points=pairs(product["monthlySoldHistory"],now)
        # Require at least one observation in each period; reject any
        # nonpositive reading in the window. No inference from stale carry-forward.
        for m in range(12):
            lo=start+(m*365//12)*1440
            hi=start+((m+1)*365//12)*1440
            values=[v for t,v in points if lo<=t<hi]
            if not values or not all(integer(v,10,10000000) for v in values):
                return "VARIANT_MONTHLY_SOLD_EVIDENCE_HOLD"
        return "VARIANT_SPECIFIC_DEMAND_REVIEW_REQUIRED"
    except (ValueError,TypeError,KeyError,IndexError,OverflowError):
        return "VARIANT_HISTORY_HOLD"
