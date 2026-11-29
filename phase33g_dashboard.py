"""Integrated synthetic competition/sourcing rehearsal. No live transport or storage."""
import json
from collections import Counter
from decimal import Decimal
from phase33a_competition import assess as structure
from phase33b_sellers import assess as sellers
from phase33c_brands import assess as brands
from phase33d_reviews import assess as reviews
from phase33e_suppliers import assess as sourcing, fixtures
from phase33f_logistics import assess as logistics_assess, logistics_fixture, CHECKS

WEIGHTS=dict(seller=15,brand=15,reviews=15,matching=15,reliability=15,cost_capital=15,logistics=10)
ZERO=('network_requests','paid_calls','database_writes','verified_opportunities')
FALSE=('live_authorized','purchases_enabled','production_ready')
ORDER={'Candidate':0,'Review':1,'Rejected':2}

def safe(r):
    if r.get('mode')!='SYNTHETIC_OFFLINE_ONLY' or any(type(r.get(k)) is not int or r[k]!=0 for k in ZERO) or any(r.get(k) is not False for k in FALSE[:2]) or r.get('production_ready',False) is not False:
        raise RuntimeError('Unsafe upstream report')

def assess(rows, *, logistics, budget_eur='750', reserve_percent=20, **ctx):
    base={k:v for k,v in ctx.items() if k not in ('target','offers','brand_evidence','seller_units','complaints','visual')}
    sc={k:ctx.get(k) for k in ('seller_units',)}; bc=dict(sc,brand_evidence=ctx.get('brand_evidence')); rc=dict(bc,complaints=ctx.get('complaints'),visual=ctx.get('visual'))
    a=structure(rows,**base); b=sellers(rows,**base,**sc); c=brands(rows,**base,**bc); d=reviews(rows,**base,**rc); e=sourcing(rows,**ctx); f=logistics_assess(rows,logistics=logistics,budget_eur=budget_eur,reserve_percent=reserve_percent,**ctx)
    for r in (a,b,c,d,e,f):
        safe(r)
        if (r['market'],r['engine'])!=(a['market'],a['engine']): raise RuntimeError('Stage scope mismatch')
    if not (b['upstream_status']==a['status'] and c['upstream_status']==b['status'] and d['upstream_status']==c['status'] and e['upstream_status']==d['status']): raise RuntimeError('Stage decision mismatch')
    key=lambda r:(r['supplier_ref'],r['offer_ref'])
    em={key(r):r for r in e['offers']}; fm={key(r):r for r in f['offers']}
    if len(em)!=len(e['offers']) or len(fm)!=len(f['offers']) or em.keys()!=fm.keys(): raise RuntimeError('Offer scope mismatch')
    quotes={}; conflicts=set()
    for q in logistics:
        k=key(q)
        if k in quotes and quotes[k]!=q: conflicts.add(k)
        else: quotes[k]=q
    result=[]
    for k,o in em.items():
        l=fm[k]; q=quotes.get(k) if k not in conflicts else None
        if l['currency']!=e['currency'] or o['currency']!=e['currency']: raise RuntimeError('Currency mismatch')
        statuses=[b['status'],c['status'],d['status'],o['status'],l['status']]
        if any(s not in ('SYNTHETIC_REJECT','REVIEW_REQUIRED','SYNTHETIC_SCREENING_CANDIDATE','SYNTHETIC_SOURCING_CANDIDATE','SYNTHETIC_LOGISTICS_CANDIDATE') for s in statuses): raise RuntimeError('Unknown stage status')
        rejected='SYNTHETIC_REJECT' in statuses or any(r['hard_flags'] for r in (b,c,d,o,l))
        review=a['status']!='SYNTHETIC_STRUCTURE_READY' or 'REVIEW_REQUIRED' in statuses or any(r['reasons'] for r in (a,b,c,d,o,l))
        # Points represent observable synthetic rule satisfaction, not probability or profit.
        # Upstream flags affect decision, not all downstream component points.
        seller= None if b['listing_hhi'] is None else 15 if b['listing_hhi']<2500 and b['top_seller_listing_pct']<50 else 0
        if a['engine']=='FBA_LAUNCH':
            seller=None if b['qualifying_seller_count'] is None or b['price_floor'] is None else (seller if b['qualifying_seller_count']>=5 and b['price_qualifying_count']>=5 else 0)
        brand=None if not c['brand_evidence_complete'] or c['owner_hhi'] is None else 15 if c['owner_hhi']<2500 and c['top_owner_listing_pct']<50 else 0
        if brand is not None and a['engine']=='FBA_LAUNCH' and (c['major_or_amazon_count']>5 or c['private_label_fba_count']<=7): brand=0
        rev=None if d['review_landscape']=='UNKNOWN' or d['median_rating'] is None else (15 if d['review_landscape']=='PASS' else 7 if d['review_landscape']=='SOFT_PASS' else 0) if a['engine']=='FBA_LAUNCH' else (15 if d['median_rating']>=3.5 else 0)
        # The sourcing module never establishes manufacturing suitability.
        matching=0 if any(x.endswith('_CONFLICT') or x=='NON_NEW' for x in o['hard_flags']) else None if a['engine']=='FBA_LAUNCH' or any(x.endswith('_UNKNOWN') or x in ('CONFLICTING_OFFER','STALE_OFFER') for x in o['reasons']) else 15
        stale='STALE_LOGISTICS' in l['reasons']
        reliability=None if q is None or stale or any(q[x]=='UNKNOWN' for x in CHECKS) else 15 if all(q[x]=='PASS' for x in CHECKS) else 0
        cash=Decimal(l['cash_required_eur']) if l['cash_required_eur'] is not None else None
        usable=Decimal(f['available_eur']); ratio=cash/usable if cash is not None else None
        # Cost-capital points are affordability bands, not margin; no cross-currency unit-price comparison.
        cost=None if ratio is None else 15 if ratio<=Decimal('.4') else 10 if ratio<=Decimal('.7') else 5 if ratio<=1 else 0
        parcel=l['parcel_screen']; log=None if q is None or stale or parcel=='UNKNOWN' or q['lead_days'] is None else 10 if parcel=='WITHIN_PROVISIONAL_ENVELOPE' and q['lead_days']<=30 else 0
        components=dict(seller=seller,brand=brand,reviews=rev,matching=matching,reliability=reliability,cost_capital=cost,logistics=log)
        coverage=sum(WEIGHTS[x] for x,v in components.items() if v is not None)
        score=sum(v or 0 for v in components.values()) if coverage else None
        decision='Rejected' if rejected else 'Review' if review or coverage<100 or score<70 else 'Candidate'
        reasons=sorted(set(x for r in (a,b,c,d,o,l) for x in r.get('reasons',[])+r.get('hard_flags',[])))
        if coverage<100: reasons.append('INCOMPLETE_SCORE_COMPONENTS')
        if score is not None and score<70: reasons.append('BELOW_PROVISIONAL_SCORE_THRESHOLD')
        result.append(dict(supplier_ref=k[0],offer_ref=k[1],market=e['market'],engine=e['engine'],target_asin=e['target_asin'],currency=e['currency'],kind=o['kind'],moq_packs=o['moq_packs'],decision=decision,score=score,component_coverage_points=coverage,components=components,reasons=reasons,stage_statuses=dict(structure=a['status'],seller=b['status'],brand=c['status'],reviews=d['status'],matching=o['status'],logistics=l['status']),cash_required_eur=l['cash_required_eur'],available_eur=f['available_eur'],net_landed_per_pack=l['net_landed_per_pack'],parcel_screen=parcel,**{x:0 for x in ZERO},**{x:False for x in FALSE}))
    return dict(phase='3.3G',mode='SYNTHETIC_OFFLINE_ONLY',market=e['market'],engine=e['engine'],rows=result,**{x:0 for x in ZERO},**{x:False for x in FALSE})

def research():
    r,c=fixtures(); q=logistics_fixture(c); u,k=fixtures('UK','FBA_LAUNCH'); z=logistics_fixture(k)
    cases={'irish':assess(r,logistics=q,**c),'uk_fba':assess(u,logistics=z,**k),'missing_cost':assess(r,logistics=[dict(q[0],freight=None)]+q[1:],**c),'supplier_failure':assess(r,logistics=[dict(q[0],business_identity='FAIL')]+q[1:],**c)}
    rows=[dict(x,scenario=name) for name,v in cases.items() for x in v['rows']]
    rows.sort(key=lambda x:(ORDER[x['decision']],-(x['score'] or 0),x['scenario'],x['supplier_ref'],x['offer_ref']))
    return dict(phase='3.3G',mode='SYNTHETIC_OFFLINE_ONLY',status='COMPLETE',fixture_as_of=c['as_of'],assessed=len(rows),counts=dict(Counter(x['decision'] for x in rows)),weights=WEIGHTS,rows=rows,**{x:0 for x in ZERO},**{x:False for x in FALSE},profitability_verified=False,confidence_calibrated=False)

def filtered(report,decision='All',market='All',engine='All',scenario='All'):
    if decision not in ('All',*ORDER) or market not in ('All','UK','IE') or engine not in ('All','RESELLING','FBA_LAUNCH') or scenario not in ('All','irish','uk_fba','missing_cost','supplier_failure'): raise ValueError('Invalid filter')
    return [r for r in report['rows'] if all(v=='All' or r[k]==v for k,v in [('decision',decision),('market',market),('engine',engine),('scenario',scenario)])]

def render_preview(st):
    import pandas as pd
    r=research(); st.warning('Synthetic competition and sourcing rehearsal only. No verified suppliers, demand, profit or purchase advice. Fixed fixture: '+r['fixture_as_of'])
    for col,label,value in zip(st.columns(4),['Offers assessed','Candidates','Review','Rejected'],[r['assessed'],*[r['counts'].get(k,0) for k in ORDER]]): col.metric(label,value)
    decision=st.selectbox('Competition decision',['All',*ORDER],key='phase33g_decision')
    market=st.selectbox('Sourcing marketplace',['All','UK','IE'],key='phase33g_market')
    engine=st.selectbox('Sourcing engine',['All','RESELLING','FBA_LAUNCH'],key='phase33g_engine')
    scenario=st.selectbox('Rehearsal scenario',['All','irish','uk_fba','missing_cost','supplier_failure'],key='phase33g_scenario')
    rows=filtered(r,decision,market,engine,scenario)
    fields=('scenario','supplier_ref','offer_ref','market','engine','decision','score','component_coverage_points','moq_packs','cash_required_eur','net_landed_per_pack','currency')
    st.dataframe(pd.DataFrame([{k:x[k] for k in fields} for x in rows],columns=fields),hide_index=True)
    if not rows: st.info('No matching offers.'); return
    names=[f"{x['scenario']} / {x['supplier_ref']} / {x['offer_ref']}" for x in rows]
    name=st.selectbox('Supplier assessment details',names,key='phase33g_details'); x=rows[names.index(name)]
    st.write('Decision:',x['decision'],'Reasons:',x['reasons']); st.write('Earlier stages:',x['stage_statuses'])
    st.dataframe([dict(component=k,points=v,maximum=WEIGHTS[k]) for k,v in x['components'].items()],hide_index=True)
    st.write('Cash required (EUR):',x['cash_required_eur'],'Available (EUR):',x['available_eur'],'Net landed per pack:',x['net_landed_per_pack'],x['currency'])
    # Compare only within one scenario, market and currency; don't mix repeated fixture offers.
    comparable=[y for y in rows if y['scenario']==x['scenario'] and y['decision']=='Candidate' and y['net_landed_per_pack'] is not None]
    if comparable:
        st.caption('Eligible fixture offers only, within the selected scenario; net landed cost in '+x['currency'])
        st.bar_chart(pd.DataFrame([{'offer':y['supplier_ref']+'/'+y['offer_ref'],'landed':float(y['net_landed_per_pack'])} for y in comparable]).set_index('offer'))
    st.caption('Coverage is weighted component completeness, not statistical confidence. Scores do not estimate profit. Each offer is assessed independently; no combined allocation. The preview recomputes fixtures, not scheduled artifacts.')

if __name__=='__main__': print(json.dumps(research(),indent=2,allow_nan=False))
