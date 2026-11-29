"""Phase 4.0A: deterministic offline discovery routing and scoped screening rehearsal."""
import json
from datetime import date
from decimal import Decimal
from collections import Counter
from hashlib import sha256
from phase31a_providers import plan
from phase32a_quality import fixture
from phase32f_scoring import assess_risk
from phase33g_dashboard import assess as competition
from phase34c_operating import inputs
from phase34d_metrics import assess as metrics, policy_fixture
from phase34e_stress import assess as stress
from phase34f_capital import assess as capital, policy_for
from phase34g_dashboard import combine

SAFETY=dict(network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0,live_authorized=False,purchases_enabled=False,production_ready=False)
MARKETS={'IE':'EUR','UK':'GBP'}
ENGINES=('RESELLING','FBA_LAUNCH')
AS_OF=date(2026,11,28)
STAGES=('provider_plan','historical_demand','competition_supplier','profitability','consolidation')


def policy(budget=750,reserve=20):
    if type(budget) is not int or not 500<=budget<=1000 or type(reserve) is not int or not 0<=reserve<=50:
        raise ValueError('INVALID_BUDGET_POLICY')
    return dict(budget_eur=budget,reserve_percent=reserve,available_eur=str(Decimal(budget)*(100-reserve)/100))


def route(market,engine,*,provider='synthetic',budget=750,reserve=20):
    if market not in MARKETS or engine not in ENGINES: raise ValueError('INVALID_ROUTE')
    p=policy(budget,reserve)
    plans=[plan(provider,market,c,engine,environ={}) for c in ('discovery','catalogue','offers','history')]
    scope=dict(market=market,currency=MARKETS[market],engine=engine,destination='AMAZON',provider=provider,**p,as_of=AS_OF.isoformat())
    key=sha256(json.dumps(scope,sort_keys=True).encode()).hexdigest()
    return dict(**scope,run_key=key,provider_plans=plans,stages=list(STAGES),status='OFFLINE_ROUTE_READY' if provider=='synthetic' else 'PROVIDER_BLOCKED',**SAFETY)


def safe(r):
    for k,v in SAFETY.items():
        if k in r and (type(r[k]) is not type(v) or r[k]!=v): raise ValueError('UNSAFE_STAGE:'+k)
    for k in ('network_requests','paid_calls','database_writes','verified_opportunities','live_authorized','purchases_enabled'):
        if k not in r: raise ValueError('MISSING_STAGE_SAFETY:'+k)


def scoped(r,scope,target,field):
    safe(r)
    if any(r.get(k)!=scope[k] for k in ('market','currency','engine')) or r.get(field)!=target: raise ValueError('STAGE_SCOPE_MISMATCH')


def merge(scope,target,demand,comp,finance):
    scoped(demand,scope,target,'asin')
    if demand.get('phase')!='3.2F' or demand.get('mode')!='OFFLINE_HEURISTIC_ONLY' or demand.get('source')!='synthetic': raise ValueError('DEMAND_CONTRACT_MISMATCH')
    safe(comp)
    if comp.get('phase')!='3.3G' or comp.get('mode')!='SYNTHETIC_OFFLINE_ONLY' or any(comp.get(k)!=scope[k] for k in ('market','engine')): raise ValueError('COMPETITION_CONTRACT_MISMATCH')
    history=demand.get('status')
    if history not in ('BLOCKED_INSUFFICIENT_EVIDENCE','REJECT_UPSTREAM_OR_PRICE','REVIEW_REQUIRED','PROVISIONAL_12_MONTH_CANDIDATE','SYNTHETIC_24_MONTH_CANDIDATE'): raise ValueError('UNKNOWN_DEMAND_DECISION')
    if demand.get('months') not in (12,24): raise ValueError('INVALID_HISTORY_WINDOW')
    ix={}; seen=set(); rows=[]
    for c in comp['rows']:
        scoped(c,scope,target,'target_asin'); k=(c['supplier_ref'],c['offer_ref'])
        if k in ix: raise ValueError('DUPLICATE_SUPPLIER')
        ix[k]=c
    for f in finance:
        scoped(f,scope,target,'target_asin'); k=(f['supplier_ref'],f['offer_ref']); method=f['method']
        if k not in ix or f['marketplace']!=scope['destination'] or method not in ('FBA','FBM'): raise ValueError('FINANCE_SCOPE_MISMATCH')
        if (*k,method) in seen: raise ValueError('DUPLICATE_FINANCE')
        seen.add((*k,method)); c=ix[k]
        if any(x['decision'] not in ('Candidate','Review','Rejected') for x in (c,f)): raise ValueError('UNKNOWN_STAGE_DECISION')
        if any(f.get(x) is not None and Decimal(str(f[x]))<0 for x in ('peak_cash_eur','funding_gap_eur','available_eur')): raise ValueError('INVALID_CAPITAL')
        if f.get('available_eur') is not None and Decimal(f['available_eur'])!=Decimal(scope['available_eur']): raise ValueError('BUDGET_SCOPE_MISMATCH')
        reasons=[]
        if history!='SYNTHETIC_24_MONTH_CANDIDATE': reasons.append('DEMAND:'+history)
        if c['decision']!='Candidate': reasons.append('COMPETITION:'+c['decision'])
        if f['decision']!='Candidate': reasons.append('FINANCE:'+f['decision'])
        if scope['engine']=='FBA_LAUNCH': reasons.append('NEW_PRODUCT_SPECIFICATION_NOT_ASSESSED')
        # The financial selling-price scenario is not tied to the historical reference in 4.0A.
        reasons.append('HISTORICAL_PRICE_NOT_LINKED_TO_FINANCIAL_SCENARIO')
        rejected=history.startswith('REJECT_') or 'Rejected' in (c['decision'],f['decision']) or (f.get('funding_gap_eur') is not None and Decimal(f['funding_gap_eur'])>0)
        rows.append(dict(target_asin=target,supplier_ref=k[0],offer_ref=k[1],method=method,market=scope['market'],currency=scope['currency'],engine=scope['engine'],demand_status=history,competition_decision=c['decision'],finance_decision=f['decision'],historical_score=demand['historical_score'],competition_score=c['score'],financial_score=f['score'],peak_cash_eur=f['peak_cash_eur'],funding_gap_eur=f['funding_gap_eur'],decision='Rejected' if rejected else 'Review',reasons=reasons,**SAFETY))
    if seen!={(a,b,m) for a,b in ix for m in ('FBA','FBM')} or not seen: raise ValueError('INCOMPLETE_FINANCE_SCOPE')
    return sorted(rows,key=lambda x:(x['supplier_ref'],x['offer_ref'],x['method']))


def execute(market,engine,*,provider='synthetic',budget=750,reserve=20):
    scope=route(market,engine,provider=provider,budget=budget,reserve=reserve)
    result=dict(scope=scope,rows=[],stage_status={'provider_plan':scope['status']},**SAFETY)
    if scope['status']=='PROVIDER_BLOCKED':
        result['status']='BLOCKED'; return result
    rows,ctx=inputs(market,engine,'AMAZON'); target=ctx['target']['asin']
    # Explicitly create history for this same artificial reference ASIN, never relabel real evidence.
    historical=[dict(r,asin=target) for r in fixture(AS_OF,24,True,market)]
    d=assess_risk(historical,market=market,asin=target,as_of=AS_OF,months=24,engine=engine)
    ctx.update(budget_eur=str(budget),reserve_percent=reserve)
    c=competition(rows,**{k:v for k,v in ctx.items() if k not in ('sale','fee','schedules','extras','operating')})
    p=policy_fixture(ctx); m=metrics(rows,policy=p,**ctx); s=stress(rows,policy=p,**ctx); a=capital(rows,policy=p,capital_policy=policy_for(ctx),**ctx)
    f=combine(m,s,a)
    result.update(status='SYNTHETIC_REHEARSAL_COMPLETE',target_asin=target,rows=merge(scope,target,d,c,f))
    result['stage_status'].update(historical_demand=d['status'],competition_supplier='EXECUTED',profitability='EXECUTED',consolidation='COMPLETE')
    return result


def report():
    lanes=[execute(m,e) for m in MARKETS for e in ENGINES]
    blocked=[route(m,e,provider=p) for m in MARKETS for e in ENGINES for p in ('authorized_feed','keepa','amazon_official','dataforseo')]
    rows=[r for lane in lanes for r in lane['rows']]
    return dict(phase='4.0A',mode='SYNTHETIC_OFFLINE_ONLY',status='COMPLETE',lanes=lanes,blocked_provider_routes=blocked,assessed=len(rows),counts=dict(Counter(r['decision'] for r in rows)),**SAFETY)

if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
