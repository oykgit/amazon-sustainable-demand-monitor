"""Phase 4.1: offline evidence-linked research ranking and bounded lot allocation.
Hashes establish local integrity, not provider authenticity. Never authorizes purchases.
"""
import json
from collections import Counter, defaultdict
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from hashlib import sha256
from phase40a_orchestration import SAFETY, MARKETS, policy
from phase40completion_a import report as financial_report
from phase40c_reselling import fixtures as resale_fixture, screen as resale_screen, target_identity
from phase40d_launch import fixtures as launch_fixture, screen as launch_screen
from phase40e_enrichment import history, hist_fixture, price_link
from phase31d_offers import process, AS_OF

WEIGHTS={'RESELLING':dict(demand=30,profitability=45,competition=15,supplier=10),
         'FBA_LAUNCH':dict(demand=20,profitability=20,reviews=15,brand=10,seasonality=10,visual=10,logistics=10,keyword=5)}

def digest(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def num(x):
    if x is None or isinstance(x,bool):raise ValueError('INVALID_NUMBER')
    v=D(str(x))
    if not v.is_finite():raise ValueError('INVALID_NUMBER')
    return v

def key(i):
    if i['market'] not in MARKETS or i['engine'] not in WEIGHTS:raise ValueError('INVALID_SCOPE')
    if (i['engine']=='FBA_LAUNCH') != bool(i['design_id']):raise ValueError('INVALID_DESIGN_SCOPE')
    return tuple(i[k] for k in ('market','engine','reference_asin','source_ref','design_id'))

def safe(x):
    for k,v in SAFETY.items():
        if k not in x or type(x[k]) is not type(v) or x[k]!=v:raise ValueError('UNSAFE_REPORT:'+k)

def evidence_index():
    out={}
    for market in MARKETS:
        rows,dest,src=resale_fixture(market)
        for a in resale_screen(market,rows,dest,src,gbp_to_eur='1.20')['assessments']:
            if a['status']!='ENRICHMENT_QUEUE':continue
            asin=a['asin']; ref=a['source_ref']; cat=target_identity(next(r for r in rows if r['asin']==asin)); offers=dest[asin]
            if any(target_identity(o['catalogue'])!=cat for o in offers):raise ValueError('OFFER_SCOPE_MISMATCH')
            q=next(r for r in src[asin] if r['ref']==ref)
            hrows=hist_fixture(market,[asin])[asin]; h=history(hrows,market,asin,'RESELLING')
            g=process(offers,as_of=AS_OF)['groups'][0]
            i=dict(market=market,engine='RESELLING',reference_asin=asin,source_ref=ref,design_id=None)
            out[key(i)]=dict(identity=i,group='GTIN:'+cat['gtin'],quantity=q['moq'],history=[h],current=a['minimum_delivered_price'],competition=dict(comparable_offers=g['comparable_offers'],distinct_sellers=g['distinct_fixture_sellers'],fulfilment_counts=g['fulfilment_counts'],scope='EXACT_ASIN_OFFER_SAMPLE',complete=False),supplier_complete=False,source_digest=digest(q),history_digest=digest(hrows),competition_digest=digest(offers),source=q)
        rows,data=launch_fixture(market)
        for a in launch_screen(market,rows,data)['assessments']:
            if a['status']!='ENRICHMENT_QUEUE':continue
            rec=data[a['category'],a['keyword']]; refs=a['reference_asins']; hrs=hist_fixture(market,refs); hs=[history(hrs[x],market,x,'FBA_LAUNCH') for x in refs]
            for q in rec['quotes']:
                if not any(z['supplier_ref']==q['supplier_ref'] and z['status']=='ENRICHMENT_QUEUE' for z in a['quotes']):continue
                i=dict(market=market,engine='FBA_LAUNCH',reference_asin=refs[0],source_ref=q['supplier_ref'],design_id=a['design_id'])
                out[key(i)]=dict(identity=dict(i,reference_asins=refs),group='DESIGN:'+a['design_id'],quantity=q['moq'],history=hs,current=str(min(num(x['price']) for x in rec['listings'])),competition=dict(scope='REFERENCE_NICHE',complete=True,seller=a['seller_summary'],brand=a['brand_summary'],review=a['review_summary']),supplier_complete=False,source_digest=digest(q),history_digest=digest(hrs),competition_digest=digest(rec['listings']),source=q)
    return out

def score(e,m):
    engine=e['identity']['engine']; w=WEIGHTS[engine]; hs=e['history']; c=e['competition']; p={k:None for k in w}
    if hs and all(h['historical_score'] is not None for h in hs):p['demand']=min(num(h['historical_score']) for h in hs)
    if m['score'] is not None and m['component_coverage_points']==100:p['profitability']=num(m['score'])
    if engine=='FBA_LAUNCH':
        if all(h['months']==24 and h['components']['seasonality'] is not None for h in hs):p['seasonality']=min(num(h['components']['seasonality'])*100/15 for h in hs)
        if c['complete']:
            p['reviews']={'PASS':D(100),'SOFT_PASS':D(50),'FAIL':D(0)}.get(c['review']['review_landscape'])
            if c['brand']['brand_evidence_complete']:p['brand']=D(100) if c['brand']['status']=='SYNTHETIC_SCREENING_CANDIDATE' else D(0)
            p['visual']={'SYNTHETIC_PASS':D(100),'SYNTHETIC_FAIL':D(0)}.get(c['review']['visual_status'])
    # No fabricated competition, supplier, keyword volume or logistics score.
    if any(v is not None and not 0<=v<=100 for v in p.values()):raise ValueError('INVALID_SCORE_COMPONENT')
    coverage=sum(w[k] for k,v in p.items() if v is not None)
    return dict(weights=w,components={k:str(v) if v is not None else None for k,v in p.items()},coverage=coverage,score=str(sum((v*w[k]/100 for k,v in p.items() if v is not None),D(0)).quantize(D('.01'))))

def rank(financial,evidence):
    safe(financial)
    if financial['phase']!='4.0_COMPLETION_A' or financial['mode']!='SYNTHETIC_OFFLINE_ONLY':raise ValueError('INVALID_FINANCIAL_REPORT')
    seen=set(); result=[]
    for o in financial['opportunities']:
        safe(o); i=o['identity']; k=key(i)
        if k in seen or k not in evidence:raise ValueError('MISSING_OR_DUPLICATE_EVIDENCE')
        seen.add(k); e=evidence[k]
        if i!=e['identity']:raise ValueError('EVIDENCE_IDENTITY_MISMATCH')
        hs=e['history']; refs=i.get('reference_asins',[i['reference_asin']])
        if {h['asin'] for h in hs}!=set(refs) or any(h['market']!=i['market'] or h['engine']!=i['engine'] for h in hs):raise ValueError('HISTORY_SCOPE_MISMATCH')
        price=price_link(e['current'],min(num(h['conservative_price']) for h in hs)); trace=o['synthetic_input_trace']; q=e['source']; offer=trace['offers'][0]
        if (offer['supplier_ref'],offer['moq'],offer['market'])!=(i['source_ref'],e['quantity'],i['market']):raise ValueError('SOURCE_SCOPE_MISMATCH')
        expected=q['price']['value'] if i['engine']=='RESELLING' else q['unit_cost']
        if num(offer['price'])!=num(expected) or num(trace['sale']['gross_item'])!=price or num(o['price_evidence']['linked'])!=price:raise ValueError('FINANCIAL_EVIDENCE_MISMATCH')
        if i['engine']=='RESELLING' and num(trace['logistics'][0]['freight'])!=num(q['shipping_quote']['value'])*e['quantity']:raise ValueError('SOURCE_SHIPPING_MISMATCH')
        if i['engine']=='FBA_LAUNCH' and (q['design_id']!=i['design_id'] or any(num(trace['logistics'][0][f])!=num(q[f]) for f in ('freight','duty','preparation','other','vat_cash'))):raise ValueError('DESIGN_QUOTE_MISMATCH')
        if len(o['methods'])!=2 or {m['method'] for m in o['methods']}!={'FBA','FBM'}:raise ValueError('METHOD_SCOPE_MISMATCH')
        methods=[]
        for m in o['methods']:
            safe(m)
            if m['market']!=i['market'] or m['currency']!=MARKETS[i['market']] or m['target_asin']!=i['reference_asin'] or m['supplier_ref']!=i['source_ref'] or num(m['gross_revenue'])!=price:raise ValueError('METHOD_IDENTITY_MISMATCH')
            if m['decision'] not in ('Rejected','Review'):raise ValueError('UNAUTHORIZED_DECISION')
            scores=score(e,m)
            hard=m['decision']=='Rejected' or any(h['status'].startswith('REJECT') for h in hs)
            reasons=set(m['reasons'])|{'PROVIDER_AUTHENTICITY_UNVERIFIED','NO_ACTUAL_PURCHASE_RECOMMENDATION'}
            if not e['competition']['complete']:reasons.add('COMPETITION_SAMPLE_INCOMPLETE')
            if scores['coverage']<100:reasons.add('INCOMPLETE_SCORE_COVERAGE')
            methods.append(dict(method=m['method'],decision='Rejected' if hard else 'Review',financial_decision=m['financial_decision'],score=scores,contribution=m['contribution_per_order'],baseline_earnings=m['scenario_earnings'],severe_earnings=m['severe_earnings'],peak_cash_eur=m['peak_cash_eur'],reasons=sorted(reasons)))
        methods.sort(key=lambda x:(x['decision']=='Rejected',-num(x['score']['score']),-num(x['contribution'] or '-1000000'),x['method']))
        result.append(dict(identity=i,group=e['group'],quantity=e['quantity'],quantity_basis='QUOTED_MINIMUM_LOT_ONLY',price=str(price),competition=e['competition'],provenance=dict(source_sha256=e['source_digest'],history_sha256=e['history_digest'],competition_sha256=e['competition_digest'],financial_sha256=digest(o),authenticated=False),methods=methods,decision='Rejected' if all(m['decision']=='Rejected' for m in methods) else 'Review',preferred_method_for_research=methods[0]['method'] if methods[0]['decision']=='Review' else None,purchase_quantity=0,**SAFETY))
    if seen!=set(evidence):raise ValueError('UNMATCHED_EVIDENCE')
    result.sort(key=lambda r:(r['identity']['engine'],r['decision']=='Rejected',-num(r['methods'][0]['score']['score']),key(r['identity'])))
    return result

def allocate(options,budget=750,reserve=20):
    """Exact bounded multiple-choice knapsack over explicit lot options in EUR.
    Separate hypothetical controls only; conservative sum of worst cash peaks.
    """
    available=num(policy(budget,reserve)['available_eur']); groups=defaultdict(list); seen=set()
    if len(options)>60:raise ValueError('ALLOCATION_LIMIT')
    for o in options:
        if not isinstance(o['id'],str) or not o['id'] or not isinstance(o['group'],str) or type(o['financial_pass']) is not bool:raise ValueError('INVALID_LOT')
        if o['id'] in seen:raise ValueError('DUPLICATE_LOT')
        seen.add(o['id'])
        if type(o['quantity']) is not int or o['quantity']<1 or o['method'] not in ('FBA','FBM') or not o['group']:raise ValueError('INVALID_LOT')
        cash=num(o['worst_cash_eur']); earnings=num(o['worst_earnings_eur'])
        if cash<=0:raise ValueError('INVALID_CASH')
        if o['financial_pass'] is True and earnings>0 and cash<=available:groups[o['group']].append((o,int((cash*100).to_integral_value(rounding=ROUND_CEILING)),int((earnings*100).to_integral_value(rounding=ROUND_FLOOR))))
    limit=int(available*100); dp={0:(0,())}
    for g in sorted(groups):
        nxt=dict(dp)
        for cost,(gain,ids) in dp.items():
            for o,c,v in groups[g]:
                if cost+c>limit:continue
                candidate=(gain+v,tuple(sorted((*ids,o['id'])))); old=nxt.get(cost+c)
                if old is None or candidate[0]>old[0] or candidate[0]==old[0] and candidate[1]<old[1]:nxt[cost+c]=candidate
        dp=nxt
    cost,(gain,ids)=min(dp.items(),key=lambda item:(-item[1][0],item[0],item[1][1]))
    return dict(available_eur=str(available),reserved_peak_eur=str(D(cost)/100),remaining_eur=str(available-D(cost)/100),worst_case_earnings_eur=str(D(gain)/100),selected=sorted([o for o in options if o['id'] in ids],key=lambda o:o['id']),mode='HYPOTHETICAL_ALLOCATION_ONLY',**SAFETY)

def controls():
    # Explicit alternative lots; numbers are test vectors, not actual supplier quotations.
    return [dict(id=i,group=g,quantity=q,method=m,worst_cash_eur=c,worst_earnings_eur=e,financial_pass=p) for i,g,q,m,c,e,p in [('A10','A',10,'FBA',200,60,True),('A20','A',20,'FBM',350,120,True),('B10','B',10,'FBA',250,100,True),('C10','C',10,'FBM',300,90,True),('D10','D',10,'FBA',100,200,False)]]

def report():
    rows=rank(financial_report(),evidence_index())
    return dict(phase='4.1',mode='SYNTHETIC_OFFLINE_ONLY',rows=rows,counts=dict(Counter(r['decision'] for r in rows)),actual_allocation=dict(allocate([]),mode='OFFLINE_NO_AUTHORIZED_LOTS',blocked_opportunities=len(rows),reason='NO_AUTHENTICATED_LIVE_EVIDENCE'),allocation_control=allocate(controls()),remaining_gates=['AUTHENTIC_PROVIDER_EVIDENCE','COMPLETE_PRODUCT_COMPETITION','LIVE_QUOTED_QUANTITY_OPTIONS','PERMANENT_SCHEDULING_AND_REPORTING'],**SAFETY)

if __name__=='__main__':print(json.dumps(report(),indent=2,allow_nan=False))
