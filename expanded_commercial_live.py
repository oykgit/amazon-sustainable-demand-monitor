"""Automatic read-only analysis of currently visible, authorized UK screens.

No external requests, no additional Keepa charge, no writes. A listing-level
offer count is a competition proxy, not market saturation. No inferred supplier
quote, tax or fees. This lane cannot confirm a commercial opportunity.
"""
from datetime import datetime, timezone
from decimal import Decimal
import re
from broad_discovery_plan import DAYS
from expanded_screening_audit import counts

FAMILY_TERMS = {f.key: f.term for day in DAYS for f in day}
STRATEGIES = ("RESELLING","GENERIC","PRIVATE_LABEL")
MISSING = ("verified supplier quotation and specification match",
           "market competition and seller eligibility",
           "applicable fee, VAT and duty evidence",
           "safety and intellectual property clearance",
           "actual FX and cash-flow requirements")

def integer(v, low, high):
    return type(v) is int and low <= v <= high

def timestamp(value):
    if not isinstance(value, str): raise ValueError("EXPIRY")
    t=datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.utcoffset() is None: raise ValueError("EXPIRY")
    return t

def analyse(rows, now=None):
    now=now or datetime.now(timezone.utc)
    if now.utcoffset() is None or type(rows) is not list or len(rows)>490:
        raise ValueError("SCREEN_SCOPE")
    visible=[]
    for row in rows:
        if not isinstance(row,dict): raise ValueError("SCREEN_SHAPE")
        if timestamp(row["expires_at"]) > now:
            visible.append(row)
    summary=counts(visible)
    results=[]
    seen=set()
    # Keep one latest screen per exact ASIN; never sum across repeated products.
    for row in sorted(visible,key=lambda x: timestamp(x["expires_at"]),reverse=True):
        if row.get("result_code")!="PRELIMINARY_DEMAND_REVIEW": continue
        asin=row.get("asin")
        p=row.get("price_pence"); n=row.get("offer_count")
        if not isinstance(asin,str) or not re.fullmatch(r"[A-Z0-9]{10}",asin):
            raise ValueError("ASIN")
        if not integer(p,500,3000) or not integer(n,1,1000):
            raise ValueError("PRICE_OR_OFFER")
        if row.get("family") not in FAMILY_TERMS or not integer(row.get("months"),12,12) or not integer(row.get("signal_months"),10,12):
            raise ValueError("DEMAND_SCOPE")
        if asin in seen: continue
        seen.add(asin)
        ceiling=max(0,p*40//100-100)
        if row.get("cost_ceiling_pence") != ceiling:
            raise ValueError("CEILING_SCOPE")
        results.append({
            "asin":asin,"family":row["family"],"observed_price_gbp":str(Decimal(p)/100),
            "observed_new_offers":n,"indicative_max_landed_cost_gbp":str(Decimal(ceiling)/100),
            "demand_signal_months":row["signal_months"],
            "comparison_status":"UNVERIFIED",
            "net_profit":None,"roi":None,"capital_required":None,
            "strategy":"UNDETERMINED",
            "sourcing_search_term":FAMILY_TERMS[row["family"]],
            "status":"SOURCE_AND_COMMERCIAL_EVIDENCE_REQUIRED",
            "expires_at":row["expires_at"],
        })
    # Rank research priority (not expected profitability). Do not penalize
    # offer count as if it were the entire market; use as a tie-break only.
    results.sort(key=lambda r:(-r["demand_signal_months"],
                               -Decimal(r["indicative_max_landed_cost_gbp"]),
                               r["observed_new_offers"],r["asin"]))
    for i,r in enumerate(results,1): r["research_priority"]=i
    return {"visible_screens":len(visible),"outcomes":summary,"research_queue":results,
            "commercial_state":"AWAITING_AUTHORIZED_SOURCES" if results else
            ("NO_PRELIMINARY_CANDIDATES" if visible else "NO_VISIBLE_EVIDENCE"),
            "verified_opportunities":None,"missing_evidence":list(MISSING),
            "budget_eur_range":[500,1000],"commercial_rank_available":False,
            "provider_calls":0,"purchases_enabled":False}
