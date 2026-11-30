"""Completion A: offline A–G financial pipeline for discovered opportunity fixtures.
Historical reports remain immutable. No provider, database or purchase actions.
"""
import json
from collections import Counter
from decimal import Decimal as D
from copy import deepcopy
from phase40a_orchestration import SAFETY, MARKETS
from phase40c_reselling import fixtures as resale_fixture, screen as resale_screen, target_identity
from phase40d_launch import fixtures as launch_fixture, screen as launch_screen
from phase40e_enrichment import history, hist_fixture, price_link
from phase33b_sellers import context, evidence
from phase33c_brands import base, brand_fixture
from phase33d_reviews import annotations, visual_fixture
from phase33f_logistics import logistics_fixture
from phase34a_revenue import assess as revenue, financial_fixture, fmt, amount
from phase34b_fulfilment import assess as fulfilment, fulfilment_fixture, ceil
from phase34c_operating import assess as operating, operating_fixture
from phase34d_metrics import assess as metrics, policy_fixture
from phase34e_stress import assess as stress, stressed_context
from phase34f_capital import assess as capital, policy_for, simulate
from phase34g_dashboard import combine


def make_context(market, engine, identity, ref, asin, current, qty, price, shipping, *, launch=None, rows=None, budget=750, reserve=20):
    """Construct explicitly synthetic fee, parcel and expense evidence. Launch uses a
    reference ASIN solely for the legacy financial contract, never a new design identity."""
    c=context(market,engine); c['query']='fixture '+asin if launch is None else launch['keyword']
    r=base() if rows is None else deepcopy(rows)
    if launch is None:r[0]=dict(r[0],asin=asin,brand=identity['brand'])
    if sum(x['asin']==asin for x in r)!=1:raise ValueError('REFERENCE_SCOPE_MISMATCH')
    # Supplier identifiers remain the originating source references, including design quotation supplier.
    o=dict(supplier_ref=ref,offer_ref=ref,kind='MANUFACTURER' if launch else 'MARKETPLACE',market=market,currency=MARKETS[market],scope='SYNTHETIC_SUPPLIER_OFFER',observed_at=c['observed_at'],identity=identity,price=str(price),moq=qty,condition='NEW',availability='IN_STOCK')
    c.update(target=dict(asin=asin,identity=identity),offers=[o],brand_evidence=brand_fixture(r,c),seller_units=evidence(r,c),complaints=annotations(r,c),visual=visual_fixture(r,c))
    q=logistics_fixture(c)[0]
    q.update(freight=fmt(D(str(shipping))*qty),duty='0',preparation='0',other='0',vat_cash='0',vat_recoverable='0')
    if launch:
        q.update({k:launch[k] for k in ('freight','duty','preparation','other','vat_cash','lead_days','weight_g','length_mm','width_mm','height_mm','fx_eur_per_currency','fx_observed_at')})
    # No assumed recovery; acquisition VAT for resale remains unknown in reality.
    s,f=financial_fixture(c); s['gross_item']=str(current); f['fee_vat_recovery_percent']='0'
    schedules,extras=fulfilment_fixture(c,s,[q]); extras=[dict(e,vat_recovery_percent='0') for e in extras]
    op=operating_fixture(c,s,extras)
    op=[dict(x,fee_credit_percent='0',resellable_percent='0',storage_monthly='0' if x['method']=='FBM' else x['storage_monthly']) for x in op]
    c.update(sale=s,fee=f,logistics=[q],schedules=schedules,extras=extras,operating=op,budget_eur=str(budget),reserve_percent=reserve)
    p=policy_fixture(c); p.update(orders=qty,fixed_overhead=fmt(D(100)+(D(launch['launch_setup']) if launch else 0)))
    return r,c,p


def cash_scenarios(rows,ctx,p,stress_report):
    """Replay Phase 3.4F cash inputs under every Phase 3.4E shock.
    No VAT recovery receipts; reserve storage for all inventory, cap dispatch by stressed orders.
    """
    out={}; cp=policy_for(ctx)
    for name,sc in stress_report['scenarios'].items():
        c=stressed_context(ctx,sc['shock']); rr=revenue(rows,**{k:v for k,v in c.items() if k not in ('operating','schedules','extras')})['rows'][0]
        ff=fulfilment(rows,**{k:v for k,v in c.items() if k!='operating'})['rows']; oo=operating(rows,**c)['rows']; q=c['logistics'][0]
        rate=D(q['fx_eur_per_currency']); n=q['moq_packs']; buffer=1+D(cp['operating_cash_buffer_percent'])/100
        for f,o,e,z in [(f,next(o for o in oo if o['method']==f['method']),next((e for e in c['extras'] if e['method']==f['method']),None),next(z for z in sc['rows'] if z['method']==f['method'])) for f in ff]:
            needed=[rr['net_revenue'],rr['fee_cash'],f['tier_charge'],f['combined_upfront_eur'],o['contribution_after_operating'],z['stressed_orders']]
            if e is None or any(v is None for v in needed):out[name,f['method']]=None;continue
            rev,fee=D(rr['net_revenue']),D(rr['fee_cash']); oe=o['operating_evidence']
            deferred=D(f['tier_charge'])+amount(e['handling_net'])+amount(e['surcharge_net']); deferred+=ceil(deferred*amount(e['vat_percent'])/100)
            returns=max(D(0),D(o['refund_net_per_return'])-D(o['fee_credit_per_return'])+amount(oe['return_handling'])+D(o['disposal_per_return']))*amount(oe['return_percent'])/100
            dispatch=ceil((deferred+max(D(0),fee-rev)+(D(o['advertising_net'])+returns+D(o['other_operating_net'])+D(o['nonreturn_inventory_loss_net']))*buffer)*rate)
            holding=max(amount(oe['holding_months']),D(cp['horizon_days'])/30)
            storage=ceil((amount(oe['storage_monthly'])*holding+amount(oe['extended_storage']))*n*buffer*rate)
            sim=simulate(quantity=n,lead=q['lead_days'],daily=cp['daily_orders'],payout=cp['payout_days'],horizon=cp['horizon_days'],available=D(f['available_eur']),upfront=D(f['combined_upfront_eur']),overhead=ceil(amount(p['fixed_overhead'])*rate),storage=storage,dispatch=dispatch,settlement=(max(D(0),rev-fee)*rate).quantize(D('.01'),rounding='ROUND_FLOOR'),order_cap=z['stressed_orders'])
            out[name,f['method']]={k:sim[k] for k in ('sold_orders','remaining_inventory','peak_cash_committed_eur','peak_funding_gap_eur','completed_cycle','sustained_cash_recovery_day')}
    return out

def evaluate(rows,ctx,p,*,identity,prior='ENRICHMENT_QUEUE'):
    if prior!='ENRICHMENT_QUEUE':return dict(identity=identity,status='REJECTED' if prior=='REJECTED' else 'REVIEW_REQUIRED',methods=[],reasons=['UPSTREAM_'+prior],**SAFETY)
    if len(ctx['offers'])!=1 or len(ctx['logistics'])!=1:raise ValueError('SINGLE_OFFER_REQUIRED')
    if (identity['market'],identity['engine'],identity['reference_asin'],identity['source_ref'])!=(ctx['market'],ctx['engine'],ctx['target']['asin'],ctx['offers'][0]['supplier_ref']):raise ValueError('FINANCIAL_IDENTITY_MISMATCH')
    a=revenue(rows,**{k:v for k,v in ctx.items() if k not in ('operating','schedules','extras')})
    b=fulfilment(rows,**{k:v for k,v in ctx.items() if k!='operating'})
    c=operating(rows,**ctx); m=metrics(rows,policy=p,**ctx); s=stress(rows,policy=p,**ctx); cap=capital(rows,policy=p,capital_policy=policy_for(ctx),**ctx)
    combined=combine(m,s,cap); cash=cash_scenarios(rows,ctx,p,s)
    result=[]
    for x in combined:
        method=x['method']; ar=a['rows'][0]; br=next(y for y in b['rows'] if y['method']==method); cr=next(y for y in c['rows'] if y['method']==method)
        reasons=['SYNTHETIC_FINANCIAL_INPUTS','PRODUCT_SPECIFIC_COST_EVIDENCE_REQUIRED','EVIDENCE_PROVENANCE_REQUIRED']
        if identity['engine']=='RESELLING':reasons.append('PRODUCT_SPECIFIC_COMPETITION_REQUIRED')
        else:reasons.append('REFERENCE_ASIN_FINANCIAL_PROXY_NOT_NEW_DESIGN_IDENTITY')
        # Never promote even a favorable financial result; FBM launch is comparison only.
        if identity['engine']=='FBA_LAUNCH' and method=='FBM':reasons.append('FBA_LAUNCH_FBM_COMPARISON_ONLY')
        stress_cash={n:cash[n,method] for n in s['scenarios']}
        if any(v is None for v in stress_cash.values()):reasons.append('STRESSED_CASH_INCOMPLETE')
        gap=any(v is not None and D(v['peak_funding_gap_eur'])>0 for v in stress_cash.values())
        if gap:reasons.append('STRESSED_WORKING_CAPITAL_SHORTFALL')
        result.append(dict(x,financial_decision=x['decision'],decision='Rejected' if x['decision']=='Rejected' or gap else 'Review',stress_cash=stress_cash,reasons=sorted(set(x['reasons']+reasons)),gross_revenue=ar['gross_revenue'],net_revenue=ar['net_revenue'],fee_net=ar['fee_net'],landed_per_pack=ar['net_landed_per_pack'],fulfilment_net=br['fulfilment_net_per_pack'],operating_net=cr['total_operating_net'],before_operating=br['remaining_contribution'],stress_scenarios={n:next(y for y in z['rows'] if y['method']==method) for n,z in s['scenarios'].items()}))
    return dict(identity=identity,synthetic_input_trace=dict(sale=ctx['sale'],fee=ctx['fee'],logistics=ctx['logistics'],offers=ctx['offers'],schedules=ctx['schedules'],extras=ctx['extras'],operating=ctx['operating'],policy=p),status='REJECTED' if all(x['decision']=='Rejected' for x in result) else 'REVIEW_REQUIRED',methods=result,reasons=['NO_VERIFIED_COMMERCIAL_EVIDENCE'],**SAFETY)


def report():
    result=[]
    for market in MARKETS:
        rows,dest,src=resale_fixture(market)
        for a in resale_screen(market,rows,dest,src,gbp_to_eur='1.20')['assessments']:
            if a['status']!='ENRICHMENT_QUEUE':continue
            asin=a['asin']; ref=a['source_ref']; q=next(x for x in src[asin] if x['ref']==ref)
            ident={k:target_identity(next(x for x in rows if x['asin']==asin))[k] for k in ('brand','model','variant','pack_count','gtin')}
            h=history(hist_fixture(market,[asin])[asin],market,asin,'RESELLING')
            if not h['screening_candidate']:raise ValueError('HISTORY_NOT_ELIGIBLE')
            price=price_link(a['minimum_delivered_price'],h['conservative_price'])
            r,c,p=make_context(market,'RESELLING',ident,ref,asin,price,q['moq'],q['price']['value'],q['shipping_quote']['value'])
            result.append(dict(evaluate(r,c,p,identity=dict(market=market,engine='RESELLING',reference_asin=asin,source_ref=ref,design_id=None)),price_evidence=dict(current=a['minimum_delivered_price'],historical=h['conservative_price'],linked=str(price))))
        rows,data=launch_fixture(market)
        for a in launch_screen(market,rows,data)['assessments']:
            if a['status']!='ENRICHMENT_QUEUE':continue
            rec=data[a['category'],a['keyword']]; refs=a['reference_asins']; asin=refs[0]
            hs=[history(hist_fixture(market,[x])[x],market,x,'FBA_LAUNCH') for x in refs]
            if not all(h['screening_candidate'] for h in hs):raise ValueError('HISTORY_NOT_ELIGIBLE')
            price=price_link(min(D(x['price']) for x in rec['listings']),min(D(h['conservative_price']) for h in hs))
            for q in rec['quotes']:
                if not any(z['supplier_ref']==q['supplier_ref'] and z['status']=='ENRICHMENT_QUEUE' for z in a['quotes']):continue
                if q['design_id']!=a['design_id']:raise ValueError('DESIGN_MISMATCH')
                ident=dict(brand=next(x['brand'] for x in rec['listings'] if x['asin']==asin),model=None,variant=None,pack_count=rec['design']['pack_count'],gtin=None)
                r,c,p=make_context(market,'FBA_LAUNCH',ident,q['supplier_ref'],asin,price,q['moq'],q['unit_cost'],'0',launch=q,rows=rec['listings'])
                result.append(dict(evaluate(r,c,p,identity=dict(market=market,engine='FBA_LAUNCH',reference_asin=asin,reference_asins=refs,source_ref=q['supplier_ref'],design_id=a['design_id'])),price_evidence=dict(current=str(min(D(x['price']) for x in rec['listings'])),historical=str(min(D(h['conservative_price']) for h in hs)),linked=str(price))))
    return dict(phase='4.0_COMPLETION_A',mode='SYNTHETIC_OFFLINE_ONLY',opportunities=result,method_counts=dict(Counter(x['decision'] for r in result for x in r['methods'])),**SAFETY)

if __name__=='__main__':print(json.dumps(report(),indent=2,allow_nan=False))
