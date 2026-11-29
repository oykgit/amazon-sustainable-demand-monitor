"""Synthetic FBA niche and new-specification feasibility. No live transport."""
import json
from collections import Counter
from decimal import Decimal, ROUND_CEILING
from datetime import timedelta
from hashlib import sha256
from phase40a_orchestration import SAFETY, MARKETS
from phase40b_discovery import discover, fixture as catalogue_fixture
from phase33b_sellers import context, evidence, assess as sellers
from phase33a_competition import assess as snapshot
from phase33c_brands import base, brand_fixture, assess as brands
from phase33d_reviews import assess as reviews, annotations, visual_fixture, THEMES, VISUAL
from phase31d_offers import money, timestamp
from phase33f_logistics import fx

CHECKS=('business_identity','trading_documents','product_compliance','delivery_evidence','ip_clearance','prototype_test')
COSTS=('freight','duty','preparation','other','vat_cash','launch_setup')
FIELDS=set(('market','currency','category','keyword','design_id','supplier_ref','scope','observed_at','moq','unit_cost','lead_days','weight_g','length_mm','width_mm','height_mm','fx_eur_per_currency','fx_observed_at')+CHECKS+COSTS)
DESIGN_FIELDS={'theme','feature','description','pack_count','market','category','keyword','scope'}

def design_id(d):
    if type(d) is not dict or set(d)!=DESIGN_FIELDS or d['scope']!='SYNTHETIC_NEW_DESIGN': raise ValueError('INVALID_DESIGN')
    if d['theme'] not in THEMES or d['theme']=='SAFETY' or d['feature'] not in VISUAL: raise ValueError('INVALID_DESIGN_FEATURE')
    if type(d['description']) is not str or not 10<=len(d['description'])<=300 or not d['description'].isprintable(): raise ValueError('INVALID_DESIGN_DESCRIPTION')
    if type(d['pack_count']) is not int or not 1<=d['pack_count']<=100: raise ValueError('INVALID_PACK_COUNT')
    return sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()

def assess_quote(q,d,ctx,available):
    import re
    if type(q) is not dict or set(q)!=FIELDS or q['scope']!='SYNTHETIC_MANUFACTURING_QUOTE': raise ValueError('INVALID_QUOTE')
    if any(q[k]!=d[k] for k in ('market','category','keyword')) or q['currency']!=ctx['currency'] or q['design_id']!=design_id(d): raise ValueError('QUOTE_SCOPE_MISMATCH')
    if type(q['supplier_ref']) is not str or not re.fullmatch(r'FIX-[A-Z0-9]{1,24}',q['supplier_ref']): raise ValueError('INVALID_SUPPLIER')
    now=timestamp(ctx['as_of']); observed=timestamp(q['observed_at']); reasons=[]; hard=[]
    if observed>now: raise ValueError('FUTURE_QUOTE')
    if now-observed>timedelta(hours=24): reasons.append('STALE_QUOTE')
    for k in CHECKS:
        if q[k] not in ('PASS','FAIL','UNKNOWN'): raise ValueError('INVALID_CHECK')
        if q[k]=='FAIL': hard.append(k.upper()+'_FAIL')
        elif q[k]=='UNKNOWN': reasons.append(k.upper()+'_UNKNOWN')
    for k in ('moq','lead_days','weight_g','length_mm','width_mm','height_mm'):
        v=q[k]
        if v is None: reasons.append(k.upper()+'_UNKNOWN')
        elif type(v) is not int or not 1<=v<=1000000: raise ValueError('INVALID_INTEGER')
    if q['lead_days'] is not None and q['lead_days']>30: reasons.append('LONG_LEAD_TIME')
    dims=[q[k] for k in ('length_mm','width_mm','height_mm')]
    if all(v is not None for v in dims) and any(x>y for x,y in zip(sorted(dims),[260,340,450])): hard.append('PARCEL_DIMENSIONS_EXCEEDED')
    if q['weight_g'] is not None and q['weight_g']>12000: hard.append('PARCEL_WEIGHT_EXCEEDED')
    amounts={k:None if q[k] is None else money(q[k]) for k in ('unit_cost',)+COSTS}
    if amounts['unit_cost'] is not None and amounts['unit_cost']<=0: raise ValueError('INVALID_UNIT_COST')
    if any(v is None for v in amounts.values()): reasons.append('MANUFACTURING_COST_INCOMPLETE')
    rate=fx(q['fx_eur_per_currency']); fx_time=q['fx_observed_at']
    if ctx['currency']=='EUR' and rate!=1: raise ValueError('EUR_RATE_MUST_BE_ONE')
    if fx_time is not None and timestamp(fx_time)>now: raise ValueError('FUTURE_FX')
    if rate is None or fx_time is None or now-timestamp(fx_time)>timedelta(hours=24): reasons.append('FX_EVIDENCE_INCOMPLETE')
    cash=eur=None
    if all(v is not None for v in amounts.values()) and q['moq'] is not None:
        cash=amounts['unit_cost']*q['moq']+sum(amounts[k] for k in COSTS)
        if rate is not None and 'FX_EVIDENCE_INCOMPLETE' not in reasons:
            eur=(cash*rate).quantize(Decimal('.01'),rounding=ROUND_CEILING)
            if eur>available: hard.append('ACQUISITION_BUDGET_EXCEEDED')
    return dict(supplier_ref=q['supplier_ref'],design_id=q['design_id'],moq=q['moq'],cash_commitment=None if cash is None else str(cash),cash_eur=None if eur is None else str(eur),reasons=reasons,hard_flags=hard,**SAFETY)

def screen(market, rows, evidence_by_niche, *, provider='synthetic',budget=750,reserve=20,as_of='2026-11-29T07:00:00Z'):
    lane=discover(market,'FBA_LAUNCH',rows,provider=provider,budget=budget,reserve=reserve)
    out=dict(phase='4.0D',mode='SYNTHETIC_OFFLINE_ONLY',market=market,engine='FBA_LAUNCH',scope=lane['scope'],assessments=[],**SAFETY)
    if lane['status']=='BLOCKED': return dict(out,status='BLOCKED',counts={})
    if type(rows) is not list: raise ValueError('EXPLICIT_CATALOGUE_REQUIRED')
    if type(evidence_by_niche) is not dict: raise ValueError('INVALID_BATCH')
    keys={(n['category'],n['keyword']) for n in lane['niches']}
    if set(evidence_by_niche)-keys: raise ValueError('UNDISCOVERED_NICHE')
    available=Decimal(lane['scope']['available_eur'])
    for n in lane['niches']:
        key=(n['category'],n['keyword']); rec=evidence_by_niche.get(key)
        a=dict(market=market,currency=MARKETS[market],engine='FBA_LAUNCH',category=key[0],keyword=key[1],reference_asins=n['reference_asins'],historical_demand_verified=False,manufacturing_spec_verified=False,profitability_verified=False,**SAFETY)
        reasons=['HISTORICAL_DEMAND_AND_PRICE_ENRICHMENT_PENDING','FULL_PROFITABILITY_AND_WORKING_CAPITAL_PENDING']; hard=[]
        if rec is None:
            out['assessments'].append(dict(a,status='REVIEW_REQUIRED',reasons=reasons+['NICHE_EVIDENCE_MISSING'],hard_flags=[],quotes=[])); continue
        if type(rec) is not dict or set(rec)!={'observed_at','listings','seller_units','brand_evidence','complaints','visual','design','quotes'}: raise ValueError('INVALID_NICHE_EVIDENCE')
        c=dict(context(market),query=key[1],observed_at=rec['observed_at'],as_of=as_of)
        r=rec['listings']; snap=snapshot(r,**c)
        if not set(n['reference_asins'])<= {x['asin'] for x in snap['listings']}: reasons.append('REFERENCE_ASIN_NOT_IN_SNAPSHOT')
        s=sellers(r,seller_units=rec['seller_units'],**c); b=brands(r,seller_units=rec['seller_units'],brand_evidence=rec['brand_evidence'],**c)
        v=reviews(r,seller_units=rec['seller_units'],brand_evidence=rec['brand_evidence'],complaints=rec['complaints'],visual=rec['visual'],**c)
        if v['status']=='SYNTHETIC_REJECT': hard.extend(v['hard_flags'])
        elif v['status']!='SYNTHETIC_SCREENING_CANDIDATE': reasons.extend(v['reasons'] or ['COMPETITION_REVIEW'])
        d=rec['design']; qs=rec['quotes']; quote_results=[]
        if type(qs) is not list or len(qs)>100: raise ValueError('INVALID_QUOTE_BATCH')
        if d is None:
            if qs: raise ValueError('DESIGN_REQUIRED_FOR_QUOTES')
            reasons.append('NEW_DESIGN_MISSING')
        else:
            did=design_id(d)
            if (d['market'],d['category'],d['keyword'])!=(market,*key): raise ValueError('DESIGN_SCOPE_MISMATCH')
            if d['theme'] not in {x['theme'] for x in v['improvement_hypotheses']} or d['feature']!=v['visual_feature']: reasons.append('DESIGN_EVIDENCE_NOT_LINKED')
            seen={}; conflict=set()
            for q in qs:
                qr=assess_quote(q,d,c,available); ref=qr['supplier_ref']
                if ref in seen:
                    if seen[ref][0]!=q: conflict.add(ref)
                else: seen[ref]=(q,qr)
            for ref,(_,qr) in sorted(seen.items()):
                if ref in conflict: qr=dict(qr,cash_commitment=None,cash_eur=None,reasons=['CONFLICTING_QUOTE'],hard_flags=[])
                qr['status']='REJECTED' if qr['hard_flags'] else 'REVIEW_REQUIRED' if qr['reasons'] else 'ENRICHMENT_QUEUE'
                quote_results.append(qr)
            a['design_id']=did
            if not quote_results: reasons.append('MANUFACTURING_QUOTE_MISSING')
            elif all(q['hard_flags'] for q in quote_results): hard.append('ALL_MANUFACTURING_QUOTES_REJECTED')
            elif not any(not q['hard_flags'] and not q['reasons'] for q in quote_results): reasons.append('MANUFACTURING_FEASIBILITY_REVIEW')
        status='REJECTED' if hard else 'ENRICHMENT_QUEUE' if len(reasons)==2 else 'REVIEW_REQUIRED'
        out['assessments'].append(dict(a,status=status,reasons=sorted(set(reasons)),hard_flags=sorted(set(hard)),seller_summary=s,brand_summary=b,review_summary=v,quotes=quote_results))
    return dict(out,status='SYNTHETIC_LAUNCH_DISCOVERY_COMPLETE',counts=dict(Counter(a['status'] for a in out['assessments'])))

def fixtures(market):
    rows=catalogue_fixture(market); lane=discover(market,'FBA_LAUNCH',rows); data={}
    for i,n in enumerate(lane['niches']):
        key=(n['category'],n['keyword']); c=dict(context(market),query=key[1]); r=base()
        for j,asin in enumerate(n['reference_asins']): r[j]=dict(r[j],asin=asin)
        d=dict(market=market,category=key[0],keyword=key[1],scope='SYNTHETIC_NEW_DESIGN',theme='DURABILITY',feature='PACKAGING',description='Test stronger material and protective packaging.',pack_count=1)
        q=dict(market=market,currency=MARKETS[market],category=key[0],keyword=key[1],design_id=design_id(d),supplier_ref='FIX-M1',scope='SYNTHETIC_MANUFACTURING_QUOTE',observed_at=c['observed_at'],moq=30 if i!=1 else 500,unit_cost='4.00',lead_days=14,weight_g=300,length_mm=200,width_mm=150,height_mm=100,fx_eur_per_currency='1' if market=='IE' else '1.20',fx_observed_at=c['observed_at'],freight='30',duty='0',preparation='15',other='10',vat_cash='25',launch_setup='50',**{k:'PASS' for k in CHECKS})
        data[key]=dict(observed_at=c['observed_at'],listings=r,seller_units=evidence(r,c,99 if i==2 else 120),brand_evidence=brand_fixture(r,c),complaints=annotations(r,c),visual=visual_fixture(r,c),design=d,quotes=[] if i==3 else [q])
    return rows,data

def report():
    lanes=[screen(m,*fixtures(m)) for m in MARKETS]
    blocked=[screen(m,None,None,provider=p) for m in MARKETS for p in ('authorized_feed','keepa','amazon_official','dataforseo')]
    assessments=[a for l in lanes for a in l['assessments']]
    return dict(phase='4.0D',mode='SYNTHETIC_OFFLINE_ONLY',lanes=lanes,blocked_provider_routes=blocked,assessments=len(assessments),counts=dict(Counter(a['status'] for a in assessments)),**SAFETY)

if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
