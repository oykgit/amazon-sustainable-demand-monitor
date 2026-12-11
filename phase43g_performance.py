"""Offline post-launch evidence contract and advisory; never executes actions."""
from collections import Counter
from copy import deepcopy
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from datetime import timedelta
import json
from phase43a_foundation import SAFETY, STRATEGIES, METHODS, eligibility, day, business, require_text
from phase43b_strategy import number, AS_OF
from phase43f_launch import assess as launch_assess, fixture as launch_fixture, fingerprint

DAILY=('opening','received','sold','returned_to_stock','lost','closing','gross_sales','refunds','output_tax','fees','advertising','fulfilment','cogs','other_costs','forecast_units','forecast_profit')
FIELDS=set(DAILY)|{'date'}
SUPPLY={'kind','source','observed_on','unit_cash_eur','fixed_cash_eur','moq','lead_days','incoming','committed_cash_eur','available_cash_eur','safety_days','coverage_days','supplier_id','scope_hash'}

def integer(v):
    if type(v) is not int or not 0<=v<=1000000: raise ValueError('INVALID_COUNT')
    return v

def cash(v):
    n=number(v)
    if n<0: raise ValueError('NEGATIVE_CASH')
    return n

def fmt(v): return str(v.quantize(D('.01')))

def assess(launch_inputs, launch_kw, evidence, current_classification, *, as_of):
    out=dict(mode='SYNTHETIC_OFFLINE_ONLY',status='DEFER',reason='INVALID_OR_MISSING_EVIDENCE',metrics=None,advisory=None,purchase_quantity=0,commercial_recommendation_allowed=False,owner_approval_verified=False,seller_writes=0,**SAFETY)
    try:
        today=day(as_of)
        launch=launch_assess(*launch_inputs,**launch_kw)
        if launch['status']!='OFFLINE_LAUNCH_PLAN': return dict(out,reason='UPSTREAM_LAUNCH_GATE')
        sc=launch['scope']; m,s,method,t,r,_=launch_inputs[0]
        for pid in set((t,r)):
            gate=eligibility(m,pid,current_classification.get(pid,[]),as_of=as_of)
            if gate['status']=='EXCLUDED': return dict(out,status='REJECT',reason='INGESTIBLE_PROHIBITED')
            if gate['status']!='OFFLINE_ELIGIBLE': return dict(out,reason='CURRENT_CLASSIFICATION_UNRESOLVED')
        scope_hash=fingerprint(dict(scope=sc,route=launch['route'],finance=launch['finance']))
        if type(evidence) is not dict or set(evidence)!={'kind','source','scope_hash','currency','daily','supply'} or evidence['kind']!='SYNTHETIC' or evidence['currency']!='EUR' or evidence['scope_hash']!=scope_hash: return dict(out,reason='EVIDENCE_SCOPE')
        require_text(evidence['source']); rows=evidence['daily']
        if type(rows) is not list or not 14<=len(rows)<=90: return dict(out,reason='INSUFFICIENT_WINDOW')
        totals=Counter(); previous=None; stockout=False
        for i,row in enumerate(rows):
            if type(row) is not dict or set(row)!=FIELDS or day(row['date'])!=today-timedelta(days=len(rows)-1-i): return dict(out,reason='MISSING_OR_DUPLICATE_DAY')
            v={k:integer(row[k]) for k in DAILY[:6]}; v['forecast_units']=integer(row['forecast_units'])
            for k in DAILY[6:]:
                if k!='forecast_units': v[k]=number(row[k]) if k=='forecast_profit' else cash(row[k])
            if previous is not None and v['opening']!=previous: return dict(out,reason='STOCK_CHAIN_MISMATCH')
            if v['sold']+v['lost']>v['opening']+v['received']+v['returned_to_stock'] or v['closing']!=v['opening']+v['received']+v['returned_to_stock']-v['sold']-v['lost']: return dict(out,reason='STOCK_RECONCILIATION')
            if v['refunds']+v['output_tax']>v['gross_sales']: return dict(out,reason='REVENUE_RECONCILIATION')
            previous=v['closing']; stockout|=previous==0
            totals.update(v)
        sup=evidence['supply']
        if type(sup) is not dict or set(sup)!=SUPPLY or sup['kind']!='SYNTHETIC' or sup['scope_hash']!=scope_hash or sup['supplier_id']!=launch['supplier_id'] or not 0<=(today-day(sup['observed_on'])).days<=7: return dict(out,reason='SUPPLY_EVIDENCE_SCOPE_OR_AGE')
        require_text(sup['source']); unit=cash(sup['unit_cash_eur']); fixed=cash(sup['fixed_cash_eur']); available=cash(sup['available_cash_eur']); committed=cash(sup['committed_cash_eur']); moq,lead,safety,coverage=(integer(sup[k]) for k in ('moq','lead_days','safety_days','coverage_days'))
        if not unit or not moq or not 1<=lead<=180 or not 1<=coverage<=180 or safety>90: raise ValueError('SUPPLY_POLICY')
        incoming=sup['incoming']
        if type(incoming) is not list or len(incoming)>100: raise ValueError('INCOMING')
        ids=set(); timely=0; all_incoming=0
        for lot in incoming:
            if type(lot) is not dict or set(lot)!={'id','quantity','eta'} or require_text(lot['id']) in ids or day(lot['eta'])<=today: raise ValueError('INCOMING')
            ids.add(lot['id']); qty=integer(lot['quantity']); all_incoming+=qty
            if day(lot['eta'])<=today+timedelta(days=lead): timely+=qty
        net=totals['gross_sales']-totals['refunds']-totals['output_tax']; profit=net-sum(totals[k] for k in ('fees','advertising','fulfilment','cogs','other_costs'))
        rate=D(totals['sold'])/len(rows); threshold=int((rate*(lead+safety)).to_integral_value(rounding=ROUND_CEILING)); target=int((rate*(lead+safety+coverage)).to_integral_value(rounding=ROUND_CEILING))
        policy=business(launch_kw.get('budget',750),launch_kw.get('reserve',20)); cash_limit=max(D(0),min(available,D(policy['available_eur']))-committed)
        max_qty=max(0,int(((cash_limit-fixed)/unit).to_integral_value(rounding=ROUND_FLOOR)))
        need=max(0,target-previous-all_incoming); qty=min(max(need,moq),max_qty) if need else 0
        if qty<moq: qty=0
        metrics=dict(days=len(rows),sold=totals['sold'],net_revenue_eur=fmt(net),operating_profit_eur=fmt(profit),forecast_units=totals['forecast_units'],unit_variance=totals['sold']-totals['forecast_units'],forecast_profit_eur=fmt(totals['forecast_profit']),profit_variance_eur=fmt(profit-totals['forecast_profit']),advertising_eur=fmt(totals['advertising']),refunds_eur=fmt(totals['refunds']),stock=previous,incoming=all_incoming,incoming_within_lead=timely,stock_coverage_days=fmt(D(previous)/rate) if rate else None,reorder_threshold=threshold,stockout_observed=stockout,available_reorder_cash_eur=fmt(cash_limit),max_affordable_quantity=max_qty)
        if profit<=0: action='REVIEW_SUSPEND_OR_EXIT'; qty=0
        elif stockout: action='REVIEW_CENSORED_DEMAND'; qty=0
        elif not rate: action='REVIEW_NO_SALES'; qty=0
        elif previous+timely>threshold: action='MAINTAIN'; qty=0
        elif previous+all_incoming>=target: action='REVIEW_LATE_INCOMING'; qty=0
        elif not qty: action='DEFER_CAPITAL_OR_MOQ'
        else: action='REPLENISHMENT_REVIEW'
        return dict(out,status='OFFLINE_ASSESSED',reason='SYNTHETIC_ONLY',metrics=metrics,advisory=dict(action=action,illustrative_quantity=qty,illustrative_cash_eur=fmt(unit*qty+fixed) if qty else '0.00',owner_approval_required=True,price_review_required=profit<totals['forecast_profit'],supplier_review_required=True))
    except (ValueError,TypeError,KeyError,ArithmeticError,AttributeError,IndexError,StopIteration): return out

def fixture(m='UK',s='GENERIC',method='FBA'):
    *inputs,kw=launch_fixture(m,s,method); launch=launch_assess(*inputs,**kw); sc=launch['scope']; h=fingerprint(dict(scope=sc,route=launch['route'],finance=launch['finance'])); today=day(AS_OF)+timedelta(days=14)
    rows=[]
    for i in range(14):
        rows.append(dict(date=(today-timedelta(days=13-i)).isoformat(),opening=50-3*i,received=0,sold=3,returned_to_stock=0,lost=0,closing=47-3*i,gross_sales='105',refunds='0',output_tax='17.50',fees='15',advertising='5',fulfilment='9',cogs='15',other_costs='3',forecast_units=3,forecast_profit='40'))
    evidence=dict(kind='SYNTHETIC',source='fixture:43g',scope_hash=h,currency='EUR',daily=rows,supply=dict(kind='SYNTHETIC',source='fixture:43g:supply',observed_on=today.isoformat(),unit_cash_eur='5',fixed_cash_eur='20',moq=25,lead_days=10,incoming=[],committed_cash_eur='0',available_cash_eur='400',safety_days=7,coverage_days=7,supplier_id=launch['supplier_id'],scope_hash=h))
    classes=deepcopy(inputs[0][-1]);
    for records in classes.values():
        for record in records: record['observed_on']=today.isoformat()
    return inputs,kw,evidence,classes,dict(as_of=today.isoformat())

def report():
    cases=[]
    for m in ('UK','IE'):
        for s in STRATEGIES:
            for method in METHODS:
                *a,kw=fixture(m,s,method); cases.append(dict(market=m,strategy=s,method=method,assessment=assess(*a,**kw)))
    return dict(phase='4.3G',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,counts=dict(Counter(x['assessment']['status'] for x in cases)),remaining_gates=['AUTHORIZED_SELLER_DATA','AUTHENTICATED_COST_AND_INVENTORY_EVIDENCE','ACTUAL_FORECAST_PERIOD_BINDING','PORTFOLIO_WORKING_CAPITAL','LIVE_ELIGIBILITY_AND_APPROVAL','PRICE_ADVERTISING_EXPANSION_EXIT_CALIBRATION'],**SAFETY)
if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
