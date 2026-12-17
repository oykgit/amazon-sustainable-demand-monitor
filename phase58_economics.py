"""Offline scenario economics: no current fee, tax, FX or supplier facts are asserted."""
import argparse
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, localcontext
import hashlib
import json
from pathlib import Path
import re

from phase52_architecture import canonical
from phase55_competitor_gap import demo_inputs, NOW, START, END
from phase57_branding import build_brief

VERSION = "5.8.1"
STRATEGIES = ("BRANDED_RESELLING", "GENERIC", "PRIVATE_LABEL")
CHANNELS = ("FBA", "FBM")
KEYS = {f"{s}:{c}" for s in STRATEGIES for c in CHANNELS}
LANDED = ("product_eur", "freight_eur", "duty_eur", "inbound_eur", "packaging_eur", "nonrecoverable_tax_eur")
FIXED = ("setup_eur", "design_eur", "testing_eur", "account_overhead_eur", "other_fixed_eur")
UNIT_GBP = ("fulfilment_gbp", "advertising_gbp", "return_processing_gbp")
RATES = ("sales_tax_rate", "referral_rate", "sell_through", "return_rate")
CASE_FIELDS = set(LANDED + FIXED + UNIT_GBP + RATES + ("storage_eur_per_purchased_unit", "gross_price_gbp", "fx_eur_per_gbp", "quantity", "moq", "pack_multiple"))
DELTA_FIELDS = {"manufacturing_eur_per_unit", "packaging_eur_per_unit", "other_landed_eur_per_unit",
                "design_eur_fixed", "testing_eur_fixed", "other_fixed_eur", "moq"}
STRESSES = (
    ("BASE", D("1"),D("1"),D("1"),D("1"),D("0"),D("0")),
    ("PRICE_DOWN", D(".85"),D("1"),D("1"),D("1"),D("0"),D("0")),
    ("COST_UP", D("1"),D("1.2"),D("1.1"),D("1"),D("0"),D("0")),
    ("FX_ADVERSE", D("1"),D("1"),D("1"),D(".9"),D("0"),D("0")),
    ("RETURNS_UP", D("1"),D("1"),D("1"),D("1"),D("0"),D(".1")),
    ("SELL_THROUGH_DOWN", D("1"),D("1"),D("1"),D("1"),D(".25"),D("0")),
    ("COMBINED", D(".85"),D("1.2"),D("1.1"),D(".9"),D(".25"),D(".1")),
)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def number(value, field, *, upper=D("100000"), positive=False):
    """Reject floats, NaN, exponents, booleans and excessive precision."""
    if type(value) not in (str,int) or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?",str(value)):
        raise ValueError("invalid numeric field: "+field)
    v=D(str(value))
    if v>upper or (positive and v==0):
        raise ValueError("numeric bounds: "+field)
    return v

def qty(value, field):
    if type(value) is not int or not 1<=value<=10000:
        raise ValueError("invalid quantity: "+field)
    return value

def parse_case(raw):
    if not isinstance(raw,dict) or set(raw)!=CASE_FIELDS:
        raise ValueError("case fields")
    out={}
    for k,v in raw.items():
        if v is None: out[k]=None
        elif k in ("quantity","moq","pack_multiple"): out[k]=qty(v,k)
        elif k in RATES: out[k]=number(v,k,upper=D("1") if k!="sales_tax_rate" else D("1"))
        elif k=="fx_eur_per_gbp": out[k]=number(v,k,upper=D("10"),positive=True)
        else:
            out[k]=number(v,k,positive=k=="gross_price_gbp")
            if k=="gross_price_gbp" and (out[k]<D(".01") or out[k]!=out[k].quantize(D(".01"))):
                raise ValueError("gross price must be positive whole pennies")
    return out

def parse_delta(raw):
    if not isinstance(raw,dict) or set(raw)!=DELTA_FIELDS:
        raise ValueError("increment fields")
    return {k:None if v is None else qty(v,k) if k=="moq" else number(v,k) for k,v in raw.items()}

def money(x,rounding=ROUND_HALF_UP):
    return format(x.quantize(D(".01"),rounding=rounding),"f")

def whole(x,rounding):
    return int(x.to_integral_value(rounding=rounding))

def _simulate(c, spending_limit, stress):
    name,pf,eurf,gbpf,fxf,st_down,ret_up=stress
    q=c["quantity"]
    price=(c["gross_price_gbp"]*pf).quantize(D(".01"),rounding=ROUND_HALF_UP)
    fx=c["fx_eur_per_gbp"]*fxf
    shipped=whole(D(q)*max(D(0),c["sell_through"]-st_down),ROUND_FLOOR)
    returns=whole(D(shipped)*min(D(1),c["return_rate"]+ret_up),ROUND_CEILING)
    retained=shipped-returns
    # REFUND/RESALE ASSUMPTION: full gross refund, no revenue on returned
    # units, no recovery/salvage, no referral-fee refund, no resale within cycle.
    net_receipts=D(retained)*price*fx/(1+c["sales_tax_rate"])
    landed=sum(c[k] for k in LANDED)*eurf
    fixed=sum(c[k] for k in FIXED)*eurf
    storage=c["storage_eur_per_purchased_unit"]*eurf*q
    fee=price*c["referral_rate"]*fx*gbpf
    fulfil=c["fulfilment_gbp"]*fx*gbpf
    advert=c["advertising_gbp"]*fx*gbpf
    return_unit=c["return_processing_gbp"]*fx*gbpf
    referral=fee*shipped
    fulfilment=fulfil*shipped
    advertising=advert*shipped
    return_cost=return_unit*returns
    all_in=landed*q+fixed+storage+referral+fulfilment+advertising+return_cost
    profit=net_receipts-all_in
    # Conservative modeled pre-receipt funding: pay all purchase/fixed/storage
    # and enough variable costs for ALL units to ship and be returned. No
    # assumed cash recycling, payout timing or salvage. Not a real cash forecast.
    exposure=landed*q+fixed+storage+q*(fee+fulfil+advert+return_unit)
    denom=fx*(D(retained)/(1+c["sales_tax_rate"])-D(shipped)*c["referral_rate"]*gbpf)
    nonprice=landed*q+fixed+storage+fulfilment+advertising+return_cost
    be=money(nonprice/denom,ROUND_CEILING) if denom>0 else None
    return {"scenario":name,"gross_price_gbp":money(price),"fx_eur_per_gbp":str(fx),
            "units_purchased":q,"units_shipped":shipped,"units_returned":returns,"units_retained":retained,
            "units_unsold":q-shipped,"unit_landed_eur":money(landed),"inventory_cost_eur":money(landed*q),
            "fixed_cost_eur":money(fixed),"storage_cost_eur":money(storage),
            "referral_cost_eur":money(referral),"fulfilment_cost_eur":money(fulfilment),
            "advertising_cost_eur":money(advertising),"return_processing_cost_eur":money(return_cost),
            "net_receipts_eur":money(net_receipts),"total_cost_eur":money(all_in),
            "cycle_profit_before_income_tax_eur":money(profit),
            "margin_pct":money(100*profit/net_receipts) if net_receipts else None,
            "roi_pct_on_modeled_funding":money(100*profit/exposure) if exposure else None,
            "break_even_gross_price_gbp":be,"modeled_funding_eur":money(exposure,ROUND_CEILING),
            "reserve_protected":exposure<=spending_limit,"positive_cycle_profit":profit>0}

def _evaluate(key,c,limit,variant="BASELINE",proposal_ids=()):
    strategy,channel=key.split(":")
    out={"case_id":key+":"+variant,"strategy":strategy,"channel":channel,"variant":variant,
         "proposal_ids":list(proposal_ids),"commercial_eligible":False,"purchase_authorized":False}
    missing=sorted(k for k,v in c.items() if v is None)
    if missing:
        return dict(out,status="PENDING_COST_EVIDENCE",missing_fields=missing,scenarios=None)
    if c["quantity"]<c["moq"] or c["quantity"]%c["pack_multiple"]:
        return dict(out,status="MOQ_OR_PACK_MULTIPLE_BLOCKED",missing_fields=[],scenarios=None)
    scenarios=[_simulate(c,limit,s) for s in STRESSES]
    return dict(out,status="SYNTHETIC_SCENARIO_ONLY",missing_fields=[],scenarios=scenarios,
                reserve_protected_in_all_scenarios=all(x["reserve_protected"] for x in scenarios),
                profitable_in_all_scenarios=all(x["positive_cycle_profit"] for x in scenarios))

def _improve(base,deltas):
    out=dict(base)
    mapping={"product_eur":"manufacturing_eur_per_unit","packaging_eur":"packaging_eur_per_unit",
             "inbound_eur":"other_landed_eur_per_unit","design_eur":"design_eur_fixed",
             "testing_eur":"testing_eur_fixed","other_fixed_eur":"other_fixed_eur"}
    for k, dk in mapping.items():
        values=[out[k]]+[d[dk] for d in deltas]
        out[k]=None if any(v is None for v in values) else sum(values)
    values=[out["moq"]]+[d["moq"] for d in deltas]
    out["moq"]=None if any(v is None for v in values) else max(values)
    # A proposal may only increase modeled costs; price, return rate, quantity,
    # demand, fulfilment and every other assumption remain identical.
    return out

def assess(products,rows,now,period_start,period_end,scenario):
    with localcontext() as ctx:
        ctx.prec=40
        brief=build_brief(products,rows,now,period_start,period_end)
        if not isinstance(scenario,dict) or set(scenario)!={"evidence_kind","brief_sha256","budget_eur","reserve_rate","baseline_cases","proposal_increments"}:
            raise ValueError("scenario contract")
        if scenario["evidence_kind"]!="SIMULATED" or scenario["brief_sha256"]!=digest(brief):
            raise ValueError("scenario evidence binding")
        budget=number(scenario["budget_eur"],"budget",upper=D("1000"))
        reserve=number(scenario["reserve_rate"],"reserve",upper=D("1"))
        if budget<D("500") or reserve<D(".2") or reserve>=1:
            raise ValueError("budget or reserve gate")
        limit=budget*(1-reserve)
        if not isinstance(scenario["baseline_cases"],dict) or set(scenario["baseline_cases"])!=KEYS:
            raise ValueError("six baseline cases required")
        cases={k:parse_case(v) for k,v in scenario["baseline_cases"].items()}
        source=brief["brief"]["source_proposals"] if brief["brief"] else []
        ids=sorted(p["proposal_id"] for p in source)
        inc=scenario["proposal_increments"]
        if not isinstance(inc,dict) or set(inc)!=set(ids):
            raise ValueError("proposal cost identity mismatch")
        if len(ids)>20:
            raise ValueError("too many proposals")
        increments={}
        for pid,val in inc.items():
            if not isinstance(val,dict) or set(val)!=set(CHANNELS): raise ValueError("channel increments")
            increments[pid]={c:parse_delta(v) for c,v in val.items()}
        # Fail closed when there is no brief, e.g. safety/coverage block.
        result={"status":"OFFLINE_IMPROVEMENT_ECONOMICS_READY","model_version":VERSION,
                "evidence_kind":"SIMULATED","marketplace":brief["marketplace"],
                "phase57_report_sha256":digest(brief),"scenario_sha256":digest(scenario),
                "budget_eur":money(budget),"reserve_rate":str(reserve),
                "protected_reserve_eur":money(budget*reserve,ROUND_CEILING),
                "spending_limit_eur":money(limit,ROUND_FLOOR),
                "cases":[],"improvement_comparisons":[],"research_priority":[],
                "synthetic_input":scenario, "source_proposals":source,
                "stress_definitions":[{"name":n,"price_factor":str(p),"eur_cost_factor":str(e),"gbp_fee_cost_factor":str(g),"fx_factor":str(f),"sell_through_down_pp":str(st*100),"returns_up_pp":str(rt*100)} for n,p,e,g,f,st,rt in STRESSES],
                "commercial_rank":None,"actual_profit_eur":None,"actual_demand":None,
                "actual_quotes":None,"verified_fee_schedule":False,"verified_tax_treatment":False,
                "verified_fx":False,"verified_payout_timing":False,"replenishment_plan":None,
                "cycle_duration_days":None,"income_tax_eur":None,
                "independent_evaluation":brief["independent_evaluation"],
                "improvement_price_premium_assumed":False,"improvement_return_reduction_assumed":False,
                "assumptions":"Synthetic one-batch conservative cash-cycle model. Full cost of unsold and returned stock charged; zero salvage; no fee refund credit; no pre-receipt cash recycling. Gross GBP price includes scenario sales tax; net receipts converted to EUR. Not actual Amazon fees, tax advice, quotes, revenue forecast or cash timing.",
                "blockers":brief["blockers"],"provider_requests":0,"production_writes":0,"authorized_spend_eur":0,
                "live_enabled":False,"production_ready":False,"commercial_eligible":False,"purchases_enabled":False}
        if not brief["brief"]:
            result["assessment_status"]="PENDING_EVIDENCE"
            return result
        result["assessment_status"]="SYNTHETIC_SCENARIOS_ONLY"
        by={}
        for s in STRATEGIES:
            for c in CHANNELS:
                k=s+":"+c
                item=_evaluate(k,cases[k],limit)
                result["cases"].append(item);by[k]=item
        for c in CHANNELS:
            k="PRIVATE_LABEL:"+c
            for selection in [[pid] for pid in ids]+([ids] if len(ids)>1 else []):
                variant=("IMPROVEMENT:"+selection[0]) if len(selection)==1 else "ALL_IMPROVEMENTS_ADDITIVE_COST_ASSUMPTION"
                improved=_improve(cases[k],[increments[p][c] for p in selection])
                item=_evaluate(k,improved,limit,variant,selection)
                result["cases"].append(item)
                base=by[k]
                comp={"improved_case_id":item["case_id"],"baseline_case_id":base["case_id"],
                      "proposal_ids":selection,"status":"PENDING_COST_EVIDENCE_OR_QUANTITY" if not item["scenarios"] or not base["scenarios"] else "SYNTHETIC_COMPARISON",
                      "incremental_landed_eur_per_unit":None,"incremental_cycle_profit_eur":None,"actual_commercial_value":None}
                if item["scenarios"] and base["scenarios"]:
                    landed_delta=sum(improved[k2]-cases[k][k2] for k2 in LANDED)
                    fixed_delta=sum(improved[k2]-cases[k][k2] for k2 in FIXED)
                    comp["incremental_landed_eur_per_unit"]=money(landed_delta)
                    comp["incremental_cycle_profit_eur"]=money(-landed_delta*improved["quantity"]-fixed_delta)
                    comp["comparison_basis"]="Same price, return rate, quantity and sales assumptions; added modeled costs only."
                result["improvement_comparisons"].append(comp)
        # Compare modeled standalone cases only; no real recommendation.
        rankable=[i for i in result["cases"] if i["scenarios"] and i["reserve_protected_in_all_scenarios"] and i["profitable_in_all_scenarios"]]
        rankable.sort(key=lambda i:(-D(i["scenarios"][-1]["cycle_profit_before_income_tax_eur"]), i["case_id"]))
        result["research_priority"]=[{"case_id":i["case_id"],"basis":"SYNTHETIC_STRESS_PROFIT_ONLY_NOT_COMMERCIAL_RANK"} for i in rankable]
        return result

def demo_scenario(brief):
    cases={}
    for s in STRATEGIES:
        for c in CHANNELS:
            cases[s+":"+c]=dict(product_eur={"BRANDED_RESELLING":"2.70","GENERIC":"1.75","PRIVATE_LABEL":"2.05"}[s],
                freight_eur="0.20",duty_eur="0.10",inbound_eur="0.15",packaging_eur="0.15",nonrecoverable_tax_eur="0.30",
                setup_eur="10",design_eur="15" if s=="PRIVATE_LABEL" else "0",testing_eur="20" if s=="PRIVATE_LABEL" else "0",
                account_overhead_eur="10",other_fixed_eur="5",fulfilment_gbp="2.00" if c=="FBA" else "2.50",
                advertising_gbp="0.50",return_processing_gbp="0.80",storage_eur_per_purchased_unit="0.10",
                sales_tax_rate="0.20",referral_rate="0.15",sell_through="0.90",return_rate="0.05",
                gross_price_gbp="9.99",fx_eur_per_gbp="1.15",quantity=40,moq=20,pack_multiple=5)
    inc={p["proposal_id"]:{c:dict(manufacturing_eur_per_unit="0.40",packaging_eur_per_unit="0.10",other_landed_eur_per_unit="0.05",
              design_eur_fixed="20",testing_eur_fixed="25",other_fixed_eur="5",moq=30) for c in CHANNELS} for p in (brief["brief"]["source_proposals"] if brief["brief"] else [])}
    return {"evidence_kind":"SIMULATED","brief_sha256":digest(brief),"budget_eur":"750","reserve_rate":"0.20","baseline_cases":cases,"proposal_increments":inc}

def demo():
    products,rows=demo_inputs()
    brief=build_brief(products,rows,NOW,START,END)
    r=assess(products,rows,NOW,START,END,demo_scenario(brief))
    assert len(r["cases"])==8 and len(r["improvement_comparisons"])==2
    return r

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True)
    args=p.parse_args()
    Path(args.output).write_text(json.dumps(demo(),indent=2,allow_nan=False)+"\n")
    print("OFFLINE_IMPROVEMENT_ECONOMICS_READY")
