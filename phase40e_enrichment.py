"""Offline opportunity-specific enrichment. No provider transport or investment authorization."""
import json
from collections import Counter
from datetime import date
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from phase40a_orchestration import SAFETY, MARKETS, policy
from phase40c_reselling import fixtures as resale_fixture, screen as resale_screen
from phase40d_launch import fixtures as launch_fixture, screen as launch_screen
from phase32a_quality import fixture as history_fixture
from phase32f_scoring import assess_risk
from phase34d_metrics import model
from phase34a_revenue import rounded, fmt
from phase34e_stress import MODERATE, SEVERE, FIELDS
from phase34f_capital import simulate

AS_OF=date(2026,11,28)

def money(x):
    if isinstance(x,bool) or x is None: raise ValueError('MISSING_OR_INVALID_AMOUNT')
    v=D(str(x))
    if not v.is_finite() or v<0 or v>1000000: raise ValueError('INVALID_AMOUNT')
    return v

def history(rows,market,asin,engine):
    if not rows or any(r.get('asin')!=asin or r.get('market')!=market for r in rows):
        raise ValueError('HISTORY_SCOPE_MISMATCH_OR_MISSING')
    return assess_risk(rows,market=market,asin=asin,as_of=AS_OF,months=24,engine=engine)

def price_link(current,historical):
    p=min(money(current),money(historical))
    if p<=0: raise ValueError('NONPOSITIVE_PRICE')
    return p.quantize(D('.01'),rounding=ROUND_FLOOR)

def financial(price,landed,quantity,initial,setup,market,engine,available,lead,shock):
    """Explicit synthetic cost policy; reuse Phase 3.4D arithmetic and 3.4F cash simulation.
    Initial includes acquisition cash, setup separately; no VAT recovery credited.
    """
    if type(quantity) is not int or not 1<=quantity<=1000000: raise ValueError('INVALID_QUANTITY')
    if type(lead) is not int or not 1<=lead<=365: raise ValueError('INVALID_LEAD')
    if set(shock)!=set(FIELDS) or any(type(v) is not int or not 0<=v<= (36 if k=='extra_months' else 99 if k=='price_drop' else 95 if k=='return_points' else 100) for k,v in shock.items()): raise ValueError('INVALID_SHOCK')
    scale=lambda v,k: v*(1+D(shock[k])/100)
    p=rounded(price*(1-D(shock['price_drop'])/100)); cost=rounded(scale(landed,'acquisition_rise'))
    rate=D('1.20')*(1+D(shock['fx_rise'])/100) if market=='UK' else D(1)
    vat=D(20 if market=='UK' else 23)
    sale=dict(gross_shipping='0',output_vat_percent=str(vat),vat_status='REGISTERED')
    fee=dict(basis='GROSS_ORDER',percent='15',minimum='0.30',fixed='0',fee_vat_percent=str(vat),fee_vat_recovery_percent='0')
    op=dict(ad_basis='GROSS_ORDER',acos_percent=str(D(15)*(1+D(shock['advertising_rise'])/100)),paid_share_percent='40',return_percent=str(5+shock['return_points']),refund_share_percent='100',fee_credit_percent='0',resellable_percent='0',salvage_percent='0',storage_monthly='0.15',holding_months=str(2+shock['extra_months']),extended_storage='0',return_handling='1',disposal_per_unsellable_return='0.50',other_net='0.50',nonreturn_inventory_loss_net='0')
    # No fee/stock recovery assumed; synthetic small parcel FBA only, incl VAT cash.
    fulfil=rounded(scale(D('3.50'),'fulfilment_rise')*(1+vat/100))
    net=p-rounded(p*vat/(100+vat)); referral=max(rounded(p*D('.15')),D('.30')); fee_cash=referral+rounded(referral*vat/100)
    before=net-fee_cash-cost-fulfil
    unit=model(p,cost,sale,fee,op,fulfil)
    orders=int(D(quantity)*(1-D(shock['volume_drop'])/100)); overhead=D(100)+setup
    earnings=unit*orders-overhead
    ads=rounded(p*D(op['acos_percent'])/100*D('.40'))
    ret=rounded((net+D('1.50'))*D(op['return_percent'])/100)
    storage=D('.15')*max(D(3),D(op['holding_months']))*quantity
    ceil=lambda x:x.quantize(D('.01'),rounding=ROUND_CEILING)
    dispatch=ceil((fulfil+(ads+ret+D('.50'))*D('1.20')+max(D(0),fee_cash-net))*rate)
    upfront=ceil(scale(initial,'acquisition_rise')*rate)
    sim=simulate(quantity=quantity,lead=lead,daily=3,payout=14,horizon=90,available=available,upfront=upfront,overhead=ceil(overhead*rate),storage=ceil(storage*D('1.20')*rate),dispatch=dispatch,settlement=(max(D(0),net-fee_cash)*rate).quantize(D('.01'),rounding=ROUND_FLOOR),order_cap=orders)
    return dict(price=fmt(p),landed=fmt(cost),net_revenue=fmt(net),fee_cash=fmt(fee_cash),fulfilment=fmt(fulfil),fixed_overhead_including_setup=fmt(overhead),simulated_orders=sim['sold_orders'],before_operating=fmt(before),unit_contribution=fmt(unit),margin_percent=fmt(unit/net*100) if net else None,orders=orders,earnings=fmt(earnings),peak_cash_eur=sim['peak_cash_committed_eur'],funding_gap_eur=sim['peak_funding_gap_eur'],sell_through_percent=sim['sell_through_percent'],recovery_days=sim['sustained_cash_recovery_day'],completed_cycle=sim['completed_cycle'])

def evaluate(*,market,engine,current,history_by_asin,reference_asins,landed,quantity,initial,setup,lead,budget=750,reserve=20,prior_status='ENRICHMENT_QUEUE'):
    if engine not in ('RESELLING','FBA_LAUNCH'): raise ValueError('INVALID_ENGINE')
    out=dict(market=market,engine=engine,currency=MARKETS[market],method='FBA',reference_asins=reference_asins,prior_status=prior_status,history=[],financial=None,reasons=[],**SAFETY)
    if prior_status!='ENRICHMENT_QUEUE': return dict(out,status='REJECTED' if prior_status=='REJECTED' else 'REVIEW_REQUIRED',reasons=['UPSTREAM_'+prior_status])
    if not reference_asins or len(set(reference_asins))!=len(reference_asins) or set(history_by_asin)!=set(reference_asins): return dict(out,status='REVIEW_REQUIRED',reasons=['HISTORY_SCOPE_MISMATCH_OR_MISSING'])
    try:
        h=[history(history_by_asin[a],market,a,engine) for a in reference_asins]; out['history']=h
        if any(x['status'].startswith('REJECT') for x in h): return dict(out,status='REJECTED',reasons=['HISTORICAL_REJECTION'])
        if any(not x['screening_candidate'] or x['conservative_price'] is None for x in h): return dict(out,status='REVIEW_REQUIRED',reasons=['HISTORICAL_EVIDENCE_INCOMPLETE'])
        p=price_link(current,min(money(x['conservative_price']) for x in h)); available=D(policy(budget,reserve)['available_eur'])
        if type(quantity) is not int or quantity<=0 or abs(money(landed)*quantity-money(initial))>D('.01'): raise ValueError('ACQUISITION_RECONCILIATION_FAILED')
        args=(p,money(landed),quantity,money(initial),money(setup),market,engine,available,lead)
        shocks={'baseline':dict.fromkeys(FIELDS,0),'moderate':MODERATE,'severe':SEVERE}
        for k in FIELDS: shocks[k]=dict(dict.fromkeys(FIELDS,0),**{k:MODERATE[k]})
        f={k:financial(*args,s) for k,s in shocks.items()}; out['financial']=f; out['linked_price']=fmt(p); out['current_price']=str(current)
    except (ValueError,TypeError,KeyError,ArithmeticError): return dict(out,status='REVIEW_REQUIRED',reasons=['INVALID_OR_INCOMPLETE_EVIDENCE'])
    b=f['baseline']; reasons=[]; hard=[]
    if D(b['unit_contribution'])<2 or D(b['margin_percent'] or 0)<15 or D(b['earnings'])<=0: hard.append('BASELINE_PROFIT_GATE')
    if engine=='FBA_LAUNCH' and market=='UK' and D(b['before_operating'])<7: hard.append('FBA_BASELINE_FLOOR')
    if engine=='FBA_LAUNCH' and market=='IE': reasons.append('IE_FBA_FLOOR_UNCALIBRATED')
    if any(D(x['funding_gap_eur'])>0 for x in f.values()): hard.append('WORKING_CAPITAL_SHORTFALL')
    if any(D(x['unit_contribution'])<=0 or D(x['earnings'])<=0 for x in f.values()): hard.append('STRESS_LOSS')
    if any(D(x['unit_contribution'])<3 for k,x in f.items() if k!='baseline'): reasons.append('STRESS_FLOOR_REVIEW')
    if not b['completed_cycle'] or b['recovery_days'] is None or b['recovery_days']>60: reasons.append('CAPITAL_RECOVERY_REVIEW')
    if engine=='FBA_LAUNCH': reasons.append('REFERENCE_HISTORY_NOT_NEW_DESIGN_DEMAND')
    # Explicit blockers: no actual product-specific fee/expense quotes or reselling competition yet.
    reasons+=['SYNTHETIC_COST_POLICY_ONLY','PRODUCT_SPECIFIC_COST_EVIDENCE_REQUIRED']
    if engine=='RESELLING': reasons.append('PRODUCT_SPECIFIC_COMPETITION_REQUIRED')
    return dict(out,status='REJECTED' if hard else 'REVIEW_REQUIRED',reasons=sorted(set(hard+reasons)))

def hist_fixture(market,asins):
    return {a:[dict(r,asin=a,value='18.00' if a=='B40B000002' and r['kind']=='PRICE' else r['value']) for r in history_fixture(AS_OF,24,True,market)] for a in asins}

def report():
    results=[]
    for market in MARKETS:
        rows,dest,src=resale_fixture(market); lane=resale_screen(market,rows,dest,src,gbp_to_eur='1.20')
        for a in lane['assessments']:
            if a['status']!='ENRICHMENT_QUEUE': continue
            q=next(x for x in src[a['asin']] if x['ref']==a['source_ref']); refs=[a['asin']]
            # Preliminary acquisition includes shipping; no invented supplier taxes or duties; explicit review blocker.
            r=evaluate(market=market,engine='RESELLING',current=a['minimum_delivered_price'],history_by_asin=hist_fixture(market,refs),reference_asins=refs,landed=a['acquisition_per_pack'],quantity=q['moq'],initial=a['minimum_commitment'],setup='0',lead=7)
            results.append(dict(r,asin=a['asin'],source_ref=a['source_ref']))
        rows,data=launch_fixture(market); lane=launch_screen(market,rows,data)
        for a in lane['assessments']:
            if a['status']!='ENRICHMENT_QUEUE':continue
            rec=data[a['category'],a['keyword']]; refs=a['reference_asins']
            # Current reference uses lowest comparable top-listing price; never assert new design demand.
            prices=[D(str(x['price'])) for x in rec['listings'] if x['price'] is not None]
            for q in rec['quotes']:
                qr=next((x for x in a['quotes'] if x['supplier_ref']==q['supplier_ref'] and x['status']=='ENRICHMENT_QUEUE'),None)
                if qr is None:continue
                initial=D(qr['cash_commitment'])-D(q['launch_setup']); landed=initial/q['moq']
                r=evaluate(market=market,engine='FBA_LAUNCH',current=min(prices),history_by_asin=hist_fixture(market,refs),reference_asins=refs,landed=landed,quantity=q['moq'],initial=initial,setup=q['launch_setup'],lead=q['lead_days'])
                results.append(dict(r,keyword=a['keyword'],design_id=a['design_id'],source_ref=q['supplier_ref']))
    return dict(phase='4.0E',mode='SYNTHETIC_OFFLINE_ONLY',assessments=results,counts=dict(Counter(r['status'] for r in results)),**SAFETY)

if __name__=='__main__':print(json.dumps(report(),indent=2,allow_nan=False))
