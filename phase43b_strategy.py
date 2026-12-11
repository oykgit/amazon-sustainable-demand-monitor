"""Offline three-strategy comparison; no network, writes or commercial authority.
Financial inputs are explicitly synthetic scenario summaries, not independently
calculated costs. Phase 4.3E will integrate the full financial pipeline.
"""
from collections import Counter
from decimal import Decimal, InvalidOperation
from itertools import product
import json
from phase43a_foundation import (STRATEGIES, METHODS, SAFETY, gate, scope, business,
                                  require_text, day, legacy_adapter)

PAIRS = tuple(product(STRATEGIES, METHODS))
COMMON = ('competition_acceptable', 'supplier_suitable', 'preliminary_compliance', 'fulfilment_feasible')
SPECIFIC = {
    'BRANDED_RESELLING': ('authentic_product', 'legitimate_sourcing', 'listing_eligible'),
    'GENERIC': ('genuinely_unbranded', 'generic_listing_eligible', 'functionality_demand'),
    'PRIVATE_LABEL': ('own_brand_manufacture', 'differentiation_feasible', 'ip_screen_clear', 'new_brand_demand_case'),
}
FIELDS = {'market','strategy','method','product_id','reference_id','kind','source','observed_on','demand_scope','months','sustained','checks','finance'}
FINANCE = {'currency','horizon_days','quantity','moq','peak_cash','base_profit','downside_profit'}

def number(x):
    if type(x) not in (str,int) or len(str(x))>32:
        raise ValueError('INVALID_FINANCIAL_VALUE')
    try: v=Decimal(x)
    except InvalidOperation: raise ValueError('INVALID_FINANCIAL_VALUE') from None
    if not v.is_finite() or abs(v)>1000000 or v.as_tuple().exponent < -2:
        raise ValueError('INVALID_FINANCIAL_VALUE')
    return v

def assess(market, strategy, method, target, reference, classification, claim, *, as_of, budget=750, reserve=20):
    s=scope(market,strategy,method,target,reference_id=reference,budget=budget,reserve=reserve)
    g=gate(market,strategy,method,target,classification,stage='RANKING',as_of=as_of,reference_id=reference)
    g['scope']=s  # eligibility is budget-independent; keep reported scope consistent
    result=dict(scope=s,eligibility=g,decision='DEFER',reasons=[],financial=None,commercial_recommendation_allowed=False,purchase_quantity=0,**SAFETY)
    def finish(decision,*reasons): return dict(result,decision=decision,reasons=sorted(set(reasons)))
    if g['status']=='EXCLUDED': return finish('REJECT','INGESTIBLE_PROHIBITED')
    if not g['offline_analysis_allowed']: return finish('DEFER',g['status'],*g['eligibility']['reasons'])
    if claim is None: return finish('DEFER','STRATEGY_EVIDENCE_MISSING')
    try:
        if type(claim) is not dict or set(claim)!=FIELDS: raise ValueError('INVALID_CLAIM_FIELDS')
        if tuple(claim[k] for k in ('market','strategy','method','product_id','reference_id'))!=(market,strategy,method,target,reference): raise ValueError('CLAIM_SCOPE_MISMATCH')
        if claim['kind']!='SYNTHETIC': raise ValueError('REAL_EVIDENCE_NOT_AUTHENTICATED')
        require_text(claim['source']); age=(day(as_of)-day(claim['observed_on'])).days
        if not 0<=age<=30: raise ValueError('STALE_OR_FUTURE_CLAIM')
        expected='EXACT_PRODUCT' if strategy=='BRANDED_RESELLING' else 'REFERENCE_CATEGORY'
        if claim['demand_scope']!=expected: raise ValueError('INVALID_DEMAND_SCOPE')
        if type(claim['months']) is not int or not 0<=claim['months']<=120: raise ValueError('INVALID_HISTORY_MONTHS')
        if claim['sustained'] is not None and type(claim['sustained']) is not bool: raise ValueError('INVALID_DEMAND_FLAG')
        checks=claim['checks']; required=set(COMMON+SPECIFIC[strategy])
        if type(checks) is not dict or set(checks)-required or any(v is not None and type(v) is not bool for v in checks.values()): raise ValueError('INVALID_STRATEGY_CHECKS')
        f=claim['finance']; values=None
        if f is not None:
            if type(f) is not dict or set(f)!=FINANCE or f['currency']!='EUR' or type(f['horizon_days']) is not int or f['horizon_days']!=90: raise ValueError('INVALID_FINANCE_SCOPE')
            if any(type(f[k]) is not int or not 1<=f[k]<=100000 for k in ('quantity','moq')): raise ValueError('INVALID_QUANTITY')
            cash,base,down=(number(f[k]) for k in ('peak_cash','base_profit','downside_profit'))
            if cash<=0 or down>base: raise ValueError('INVALID_SCENARIO')
            values=(cash,base,down); result['financial']=dict(f,peak_cash=str(cash),base_profit=str(base),downside_profit=str(down),downside_return_percent=str((down/cash*100).quantize(Decimal('.01'))),basis='SYNTHETIC_SUMMARY_NOT_FULL_COST_MODEL')
        result['evidence']=claim.copy()
    except (ValueError,TypeError,KeyError,InvalidOperation) as e:
        return finish('DEFER',str(e) if isinstance(e,ValueError) else 'INVALID_CLAIM')
    reject=['FAILED_'+k.upper() for k,v in checks.items() if v is False]
    missing=['MISSING_'+k.upper() for k in required if checks.get(k) is None]
    if claim['months']<12: missing.append('INSUFFICIENT_HISTORY')
    elif claim['sustained'] is False: reject.append('DEMAND_NOT_SUSTAINED')
    if claim['sustained'] is None: missing.append('DEMAND_UNVERIFIED')
    if values is None: missing.append('FINANCIAL_EVIDENCE_MISSING')
    else:
        cash,base,down=values
        if f['quantity']<f['moq']: reject.append('BELOW_MOQ')
        if cash>Decimal(business(budget,reserve)['available_eur']): missing.append('CAPITAL_LIMIT')
        if base<=0 or down<=0: reject.append('NONPOSITIVE_SCENARIO_PROFIT')
    if reject: return finish('REJECT',*reject,*missing)
    if missing: return finish('DEFER',*missing)
    return finish('OFFLINE_CANDIDATE','SYNTHETIC_ONLY','FULL_COST_AND_COMPLIANCE_VERIFICATION_REQUIRED',*(['REFERENCE_DEMAND_NOT_PROPOSED_PRODUCT_SALES'] if strategy!='BRANDED_RESELLING' else []))

def compare(market, reference, targets, classifications, claims, *, as_of,budget=750,reserve=20):
    """One reference opportunity, three distinct strategy identities, six methods.
    No preference if an alternative remains unresolved (except known unaffordability). Rank positive downside
    return on peak cash, then downside profit, then lower cash; exact ties withheld.
    """
    require_text(reference); business(budget,reserve); day(as_of)
    if type(targets) is not dict or set(targets)!=set(STRATEGIES): raise ValueError('ALL_STRATEGY_TARGETS_REQUIRED')
    for t in targets.values(): require_text(t)
    if targets['BRANDED_RESELLING']!=reference or len(set(targets.values()))!=3: raise ValueError('DISTINCT_STRATEGY_IDENTITIES_REQUIRED')
    if type(classifications) is not dict or set(classifications)-set(targets.values()): raise ValueError('INVALID_CLASSIFICATION_SCOPE')
    if type(claims) is not dict or set(claims)-set(PAIRS): raise ValueError('INVALID_ALTERNATIVE_SCOPE')
    rows=[assess(market,s,m,targets[s],reference,classifications.get(targets[s],[]),claims.get((s,m)),as_of=as_of,budget=budget,reserve=reserve) for s,m in PAIRS]
    # Reference classification must also pass; do not use an excluded or
    # unidentified reference product to seed a different strategy.
    reference_gate=rows[0]['eligibility']
    if not reference_gate['offline_analysis_allowed']:
        for row in rows:
            if row['decision']!='REJECT':
                row.update(decision='REJECT' if reference_gate['status']=='EXCLUDED' else 'DEFER',
                           reasons=sorted(set(row['reasons']+['REFERENCE_ELIGIBILITY_BLOCKED'])))
    candidates=[r for r in rows if r['decision']=='OFFLINE_CANDIDATE']
    def rank(r):
        f=r['financial']; cash=Decimal(f['peak_cash']); down=Decimal(f['downside_profit'])
        return (down/cash,down,-cash)
    ranked=sorted(candidates,key=rank,reverse=True)
    preference=None
    if any(r['decision']=='DEFER' and r['reasons']!=['CAPITAL_LIMIT'] for r in rows): reason='UNRESOLVED_ALTERNATIVES'; outcome='DEFER'
    elif not ranked and any(r['decision']=='DEFER' for r in rows): reason='NO_AFFORDABLE_ALTERNATIVE'; outcome='DEFER'
    elif not ranked: reason='NO_ELIGIBLE_ALTERNATIVE'; outcome='REJECT'
    elif len(ranked)>1 and rank(ranked[0])==rank(ranked[1]): reason='TIED_ALTERNATIVES'; outcome='DEFER'
    else:
        best=ranked[0]; preference={k:best['scope'][k] for k in ('strategy','method','product_id')}; reason='HIGHEST_SYNTHETIC_DOWNSIDE_RETURN_ON_PEAK_CASH'; outcome='OFFLINE_PREFERENCE'
    return dict(market=market,reference_id=reference,alternatives=rows,offline_preference=preference,comparison_status=outcome,commercial_outcome='REJECT' if outcome=='REJECT' else 'DEFER',reason=reason,policy='PROVISIONAL_90_DAY_DOWNSIDE_RETURN_THEN_PROFIT_THEN_CASH',commercial_recommendation_allowed=False,purchase_quantity=0,**SAFETY)

AS_OF='2026-12-11'
def fixture(market='UK',winner='GENERIC'):
    ref='FIX-REFERENCE'; targets=dict(zip(STRATEGIES,(ref,'FIX-GENERIC','FIX-PRIVATE')))
    classifications={t:[dict(market=market,product_id=t,category='KITCHEN_UTENSIL',intended_ingestion=False,kind='SYNTHETIC',source='fixture:43b',observed_on=AS_OF)] for t in targets.values()}
    claims={}
    for s,m in PAIRS:
        cash=350 if s!='PRIVATE_LABEL' else 500
        down=90 if s==winner and m=='FBA' else 20
        claims[s,m]=dict(market=market,strategy=s,method=m,product_id=targets[s],reference_id=ref,kind='SYNTHETIC',source='fixture:43b',observed_on=AS_OF,demand_scope='EXACT_PRODUCT' if s=='BRANDED_RESELLING' else 'REFERENCE_CATEGORY',months=12,sustained=True,checks={k:True for k in COMMON+SPECIFIC[s]},finance=dict(currency='EUR',horizon_days=90,quantity=50,moq=25,peak_cash=str(cash),base_profit='120',downside_profit=str(down)))
    return market,ref,targets,classifications,claims

def report():
    from phase41_recommendations import report as legacy_report
    cases=[]
    for market in ('UK','IE'):
        for winner in STRATEGIES:
            cases.append(compare(*fixture(market,winner),as_of=AS_OF))
    for scenario in ('missing','excluded','budget','tie','disabled'):
        m,r,t,e,c=fixture('US' if scenario=='disabled' else 'UK')
        if scenario=='missing': c.pop(PAIRS[0])
        if scenario=='excluded':
            for ev in e.values(): ev[0].update(category='PET_FOOD',intended_ingestion=True)
        if scenario=='budget':
            for v in c.values(): v['finance']['peak_cash']='1000'
        if scenario=='tie':
            for v in c.values(): v['finance'].update(peak_cash='350',downside_profit='20')
        cases.append(compare(m,r,t,e,c,as_of=AS_OF))
    legacy=[legacy_adapter(r,as_of=AS_OF) for r in legacy_report()['rows']]
    return dict(phase='4.3B',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,counts=dict(Counter(x['comparison_status'] for x in cases)),legacy_rows=legacy,remaining_gates=['AUTHENTICATED_CLASSIFICATION_AND_STRATEGY_EVIDENCE','SUPPLIER_AND_COMPLIANCE_INTEGRATION','FULL_FINANCIAL_PIPELINE_4.3E','LIVE_PATH_GATE_INTEGRATION','COMMERCIAL_AUTHORIZATION'],**SAFETY)

if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
