"""Same-response indicative fee analysis. Never claims actual seller profit."""
from decimal import Decimal, ROUND_CEILING
from stage5o_product_discovery import integer, pairs, series
from expanded_variant_review import review
from stage5p_operations import historical_screen

def assess(product, row, now):
    code = row["result_code"]
    if code == "VARIANT_OR_REDIRECT_HOLD":
        outcome = review(product, row["family"], now)
        if outcome == "VARIANT_SPECIFIC_DEMAND_REVIEW_REQUIRED":
            outcome = ("VARIANT_HISTORY_REVIEW_READY"
                       if historical_screen(product,row["family"],now)["result_code"]=="PRELIMINARY_DEMAND_REVIEW"
                       else "VARIANT_PRICE_RANK_REVIEW_HOLD")
        return {"status":outcome}
    if code != "PRELIMINARY_DEMAND_REVIEW":
        return None
    hold={"status":"FEE_EVIDENCE_UNAVAILABLE"}
    try:
        # Keepa fee fields reflect a provider estimate, not the user's account.
        fee=product["fbaFees"]
        if not integer(fee["lastUpdate"],now-3*1440,now+5):return hold
        if not integer(fee["pickAndPackFee"],1,3000):return hold
        # A known nonzero closing charge needs a separate fee model. Do not
        # silently absorb it into an arbitrary reserve.
        if "variableClosingFee" in product and not integer(product["variableClosingFee"],0,0):return hold
        pct=product["referralFeePercentage"]
        if type(pct) not in (int,float):return hold
        pct=Decimal(str(pct))
        if not pct.is_finite() or not 0<pct<=100:return hold
        current=series(pairs(product["csv"][1],now),[now])[0]
        if not integer(current,500,3000):return hold
        sell=min(current,row["price_pence"])
        def ceil(d):return int(Decimal(d).to_integral_value(rounding=ROUND_CEILING))
        referral=ceil(Decimal(current)*pct/100)
        # Illustrative VAT-inclusive 20% scenario (not tax advice); additional
        # reserve 10% + £0.50 incl. unverified closing/operating fees.
        vat=ceil(Decimal(sell)/6)
        reserve=ceil(Decimal(sell)/10)+50
        target=ceil(Decimal(sell)/5)
        ceiling=max(0,sell-vat-reserve-target-referral-fee["pickAndPackFee"])
        return dict(status="INDICATIVE_FEE_SCENARIO",sale_pence=sell,
                    current_price_pence=current,referral_pence=referral,
                    fulfilment_pence=fee["pickAndPackFee"],vat_scenario_pence=vat,
                    extra_reserve_pence=reserve,target_contribution_pence=target,
                    max_landed_pence=ceiling)
    except (ValueError,TypeError,KeyError,IndexError,ArithmeticError):
        return hold
