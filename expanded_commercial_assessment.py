"""Offline-only commercial assessment contract for Amazon UK.

No transport, persistence, real provider attestation or purchasing. Inputs
represent explicitly sourced evidence, not estimates inferred from Keepa rank.
The only positive result is OFFLINE_EVIDENCE_READY, never a confirmed opportunity.
All cash inputs are GBP pence, unless explicitly named EUR cents.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import re

STRATEGIES = ("RESELLING", "GENERIC", "PRIVATE_LABEL")
REQUIRED = {
    "market_price", "competition", "supplier_quote", "landed_cost", "amazon_fees",
    "tax", "fx", "safety", "ip", "seller_eligibility", "strategy_match",
}
MAX_MONEY = 100_000_000

@dataclass(frozen=True)
class Evidence:
    kind: str
    source_reference: str
    asin: str
    strategy: str
    observed_at: datetime
    expires_at: datetime
    status: str
    mode: str = "SYNTHETIC_OFFLINE_ONLY"

@dataclass(frozen=True)
class Costs:
    # Tax: revenue VAT if owed, and nonrecoverable input VAT on costs below.
    # All other costs must exclude VAT to avoid double counting.
    unit_purchase: int
    unit_inbound: int
    unit_duty: int
    unit_packaging: int
    unit_nonrecoverable_input_vat: int
    unit_other_landed: int
    unit_referral_fee: int
    unit_fulfilment_fee: int
    unit_storage: int
    unit_advertising: int
    unit_returns_reserve: int
    unit_other_operating: int
    unit_output_vat: int
    launch_fixed: int
    extra_cash_reserve: int
    moq: int

@dataclass(frozen=True)
class Scenario:
    asin: str
    strategy: str
    price_pence: int
    months: int
    signal_months: int
    offer_count: int
    screen_expires_at: datetime
    # Independently sourced competition assessment (not offer count alone).
    competition_grade: str
    costs: Costs
    eur_cents_per_gbp_pound: Decimal
    budget_eur_cents: int
    evidence: tuple[Evidence, ...]

def valid_money(n):
    return type(n) is int and 0 <= n <= MAX_MONEY

def valid_time(value):
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None

def assess(s: Scenario, now: datetime):
    if (not isinstance(s, Scenario) or not valid_time(now)
            or not isinstance(s.asin, str) or not re.fullmatch(r"[A-Z0-9]{10}", s.asin)
            or s.strategy not in STRATEGIES
            or not valid_time(s.screen_expires_at)):
        raise ValueError("ASSESSMENT_SCOPE")
    result = {"asin": s.asin, "strategy": s.strategy, "mode": "SYNTHETIC_OFFLINE_ONLY",
              "confirmed": False, "purchases_enabled": False}
    holds = []
    def held():
        return {**result, "status": "REVIEW_REQUIRED", "reasons": sorted(set(holds))}
    if (s.screen_expires_at <= now or type(s.months) is not int or s.months != 12
            or type(s.signal_months) is not int or not 10 <= s.signal_months <= 12
            or type(s.price_pence) is not int or not 500 <= s.price_pence <= 3000
            or type(s.offer_count) is not int or not 1 <= s.offer_count <= 1000):
        holds.append("PRELIMINARY_SCREEN_INVALID_OR_EXPIRED")
    if s.competition_grade not in ("LOW", "MODERATE"):
        holds.append("COMPETITION_NOT_ACCEPTED")
    valid = set()
    seen = set()
    if type(s.evidence) is not tuple:
        raise ValueError("EVIDENCE_SHAPE")
    for e in s.evidence:
        if not isinstance(e, Evidence) or e.kind not in REQUIRED:
            raise ValueError("EVIDENCE_KIND")
        if e.kind in seen:
            holds.append("DUPLICATE_EVIDENCE:" + e.kind)
        seen.add(e.kind)
        if (e.mode != "SYNTHETIC_OFFLINE_ONLY" or e.asin != s.asin or e.strategy != s.strategy
                or e.status != "PASS" or not isinstance(e.source_reference, str)
                or not e.source_reference.strip() or len(e.source_reference) > 500
                or not valid_time(e.observed_at) or not valid_time(e.expires_at)
                or not e.observed_at <= now < e.expires_at):
            holds.append("INVALID_OR_EXPIRED_EVIDENCE:" + e.kind)
        else:
            valid.add(e.kind)
    holds.extend("MISSING_EVIDENCE:" + k for k in REQUIRED - valid)
    if holds:
        return held()
    c = s.costs
    if not isinstance(c, Costs) or any(not valid_money(v) for v in vars(c).values()):
        raise ValueError("COSTS")
    if (not 1 <= c.moq <= 100_000 or c.unit_purchase <= 0
            or not valid_money(s.budget_eur_cents) or not 50_000 <= s.budget_eur_cents <= 100_000
            or not isinstance(s.eur_cents_per_gbp_pound, Decimal)
            or not s.eur_cents_per_gbp_pound.is_finite()
            or not Decimal("50") <= s.eur_cents_per_gbp_pound <= Decimal("250")):
        raise ValueError("BUDGET_OR_FX")
    landed = sum((c.unit_purchase,c.unit_inbound,c.unit_duty,c.unit_packaging,
                  c.unit_nonrecoverable_input_vat,c.unit_other_landed))
    operating = sum((c.unit_referral_fee,c.unit_fulfilment_fee,c.unit_storage,
                     c.unit_advertising,c.unit_returns_reserve,c.unit_other_operating))
    if c.unit_output_vat > s.price_pence or c.unit_referral_fee + c.unit_fulfilment_fee <= 0:
        raise ValueError("FEE_OR_TAX_INPUT")
    # Conservative simple stress: 10% lower sale price, 10% higher per-unit cost;
    # keep quoted output VAT fixed rather than assume tax savings.
    contribution = s.price_pence - c.unit_output_vat - landed - operating
    stressed_price = s.price_pence * 90 // 100
    stressed = stressed_price - c.unit_output_vat - ((landed + operating)*110+99)//100
    cash = landed*c.moq + c.launch_fixed + c.extra_cash_reserve + operating*c.moq
    euro_cash = Decimal(cash)*s.eur_cents_per_gbp_pound/100
    # Fixed costs allocated over MOQ only as a scenario, not a sales forecast.
    launch_share = (c.launch_fixed+c.moq-1)//c.moq
    net = contribution-launch_share
    stress_net = stressed-launch_share
    cash_roi = Decimal(net*c.moq)/Decimal(cash)*100
    margin = Decimal(net)/Decimal(s.price_pence)*100
    if euro_cash > Decimal(s.budget_eur_cents)*Decimal("0.8"):
        holds.append("CAPITAL_EXCEEDS_BUDGET_AFTER_RESERVE")
    if margin < 20 or cash_roi < 25 or stress_net <= 0:
        holds.append("ECONOMICS_BELOW_SCREENING_THRESHOLDS")
    return {**result,"status": "REVIEW_REQUIRED" if holds else "OFFLINE_EVIDENCE_READY",
            "reasons": holds, "landed_pence":landed, "contribution_pence":contribution,
            "illustrative_net_pence":net, "stressed_net_pence":stress_net,
            "margin_pct":str(margin.quantize(Decimal("0.01"))),
            "cash_roi_pct":str(cash_roi.quantize(Decimal("0.01"))),
            "required_eur_cents":int(euro_cash.to_integral_value(rounding="ROUND_CEILING"))}

def rank(scenarios, now):
    """Rank evidence-ready scenarios; never promote an incomplete product."""
    if len({(s.asin,s.strategy) for s in scenarios}) != len(scenarios):
        raise ValueError("DUPLICATE_SCENARIO")
    results = [assess(s,now) for s in scenarios]
    return sorted(results, key=lambda r:(r["status"]!="OFFLINE_EVIDENCE_READY",
        -Decimal(r.get("cash_roi_pct","-1000000")), -r.get("stressed_net_pence",0),
        r["asin"],r["strategy"]))
