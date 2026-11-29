"""Synthetic fulfilment comparison. No external I/O or production authorization."""
import json
from collections import Counter
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING
from phase34a_revenue import assess as revenue, financial_fixture, amount, pct, rounded, fmt, SAFETY
from phase31d_offers import timestamp
from phase33e_suppliers import fixtures
from phase33f_logistics import logistics_fixture, fx

SAFETY={**SAFETY,'fulfilment_schedule_verified':False,'carrier_quote_verified':False,'fulfilment_eligibility_verified':False}
FIELDS=set('scope market currency marketplace method observed_at effective_from effective_until tiers'.split())
TIER=set('name max_dims_mm max_weight_g charge'.split())
EXTRA=set('scope supplier_ref offer_ref target_asin market currency marketplace method observed_at cost_basis inbound_batch_net incremental_prep_net packaging_net handling_net surcharge_net vat_percent vat_recovery_percent'.split())
COSTS=('inbound_batch_net','incremental_prep_net','packaging_net','handling_net','surcharge_net')

def ceil(n): return n.quantize(Decimal('.01'),rounding=ROUND_CEILING)
def valid_dims(d): return type(d) is list and len(d)==3 and all(type(x) is int and 0<x<=1000000 for x in d)
def scope_tuple(r): return tuple(r[k] for k in ('market','currency','marketplace','method'))

def assess(rows, *, sale, fee, logistics, schedules, extras, budget_eur='750', reserve_percent=20, **ctx):
    a=revenue(rows,sale=sale,fee=fee,logistics=logistics,budget_eur=budget_eur,reserve_percent=reserve_percent,**ctx)
    now=timestamp(ctx['as_of']); methods=('FBA','FBM') if sale['marketplace']=='AMAZON' else ('FBM',)
    base=(a['market'],a['currency'],sale['marketplace']); asin=ctx['target']['asin']
    known={(r['supplier_ref'],r['offer_ref']):r for r in a['rows']}
    if type(schedules) is not list or len(schedules)>2 or type(extras) is not list or len(extras)>2000: raise ValueError('INVALID_BATCH')
    ss={}
    for s in schedules:
        if type(s) is not dict or set(s)!=FIELDS or s['scope']!='SYNTHETIC_FULFILMENT_SCHEDULE' or s['method'] not in methods or scope_tuple(s)!=base+(s['method'],) or s['method'] in ss: raise ValueError('INVALID_SCHEDULE_SCOPE')
        seen,start,end=map(timestamp,(s['observed_at'],s['effective_from'],s['effective_until']))
        if seen>now or start>=end: raise ValueError('INVALID_SCHEDULE_DATES')
        if type(s['tiers']) is not list or not 1<=len(s['tiers'])<=100: raise ValueError('INVALID_TIERS')
        previous=None; names=set()
        for t in s['tiers']:
            if type(t) is not dict or set(t)!=TIER or type(t['name']) is not str or not t['name'] or t['name'] in names or not valid_dims(t['max_dims_mm']) or type(t['max_weight_g']) is not int or not 0<t['max_weight_g']<=1000000 or amount(t['charge']) is None: raise ValueError('INVALID_TIER')
            bound=sorted(t['max_dims_mm'])+[t['max_weight_g']]
            if previous is not None and (any(x<y for x,y in zip(bound,previous)) or bound==previous): raise ValueError('UNORDERED_TIERS')
            previous=bound; names.add(t['name'])
        ss[s['method']]=(s, start<=now<end and now-seen<=timedelta(days=30))
    ee={}; conflicts=set(); duplicates=0
    for e in extras:
        if type(e) is not dict or set(e)!=EXTRA or e['scope']!='SYNTHETIC_INCREMENTAL_FULFILMENT' or e['target_asin']!=asin or e['method'] not in methods or scope_tuple(e)!=base+(e['method'],): raise ValueError('INVALID_EXTRA_SCOPE')
        if e['cost_basis']!='INCREMENTAL_AFTER_LANDED_ONLY': raise ValueError('COST_OVERLAP_UNRESOLVED')
        key=(e['supplier_ref'],e['offer_ref']); k=key+(e['method'],)
        if key not in known or timestamp(e['observed_at'])>now: raise ValueError('INVALID_EXTRA_QUOTE')
        for field in COSTS: amount(e[field])
        pct(e['vat_percent']); recovery=pct(e['vat_recovery_percent'])
        if sale['vat_status']=='NOT_REGISTERED' and recovery not in (0,None): raise ValueError('INVALID_VAT_RECOVERY')
        # Separate legs: FBA inventory inbound from own receiving point only; FBM customer delivery is tier charge.
        if e['method']=='FBM' and e['inbound_batch_net'] not in ('0','0.0','0.00',None): raise ValueError('FBM_INBOUND_ALREADY_IN_LANDED_COST')
        if k in ee:
            if ee[k]==e: duplicates+=1
            else: conflicts.add(k)
        else: ee[k]=e
    qq={}; qc=set()
    for q in logistics:
        k=(q['supplier_ref'],q['offer_ref'])
        if k in qq and qq[k]!=q: qc.add(k)
        else: qq[k]=q
    result=[]
    for key,r in known.items():
        q=qq.get(key) if key not in qc else None
        for m in methods:
            flags=list(r['reasons']); local=[]; tier=charge=net=cash=tax=recovered=remaining=extra_upfront=combined=None
            e=ee.get(key+(m,)); sched=ss.get(m)
            if sched is None: local.append('FULFILMENT_SCHEDULE_MISSING')
            elif not sched[1]: local.append('FULFILMENT_SCHEDULE_STALE_OR_INACTIVE')
            elif q is None or now-timestamp(q['observed_at'])>timedelta(hours=24) or any(q[k] is None for k in ('weight_g','length_mm','width_mm','height_mm')): local.append('PARCEL_EVIDENCE_INCOMPLETE')
            else:
                dims=sorted(q[k] for k in ('length_mm','width_mm','height_mm'))
                for t in sched[0]['tiers']:
                    if q['weight_g']<=t['max_weight_g'] and all(x<=y for x,y in zip(dims,sorted(t['max_dims_mm']))):
                        tier=t['name']; charge=amount(t['charge']); break
                if tier is None: local.append('NO_MATCHING_FULFILMENT_TIER')
            if key+(m,) in conflicts: local.append('CONFLICTING_FULFILMENT_QUOTE'); e=None
            if e is None: local.append('FULFILMENT_QUOTE_MISSING')
            elif now-timestamp(e['observed_at'])>timedelta(hours=24): local.append('STALE_FULFILMENT_QUOTE')
            elif any(e[k] is None for k in COSTS+('vat_percent','vat_recovery_percent')) or q is None or q['moq_packs'] is None or q['moq_packs']<=0: local.append('FULFILMENT_COST_INCOMPLETE')
            elif charge is not None and sale['vat_status']!='UNKNOWN':
                n=Decimal(q['moq_packs']); vat=pct(e['vat_percent']); recovery=pct(e['vat_recovery_percent']); inbound=amount(e['inbound_batch_net']); prep=amount(e['incremental_prep_net']); package=amount(e['packaging_net']); handling=amount(e['handling_net']); surcharge=amount(e['surcharge_net'])
                # Explicit cost basis: all extras net, per saleable pack except inventory inbound batch.
                pre=ceil(inbound/n)+prep+package+handling+surcharge+charge
                tax=rounded(pre*vat/100); recovered=rounded(tax*recovery/100); cash=pre+tax; net=cash-recovered
                if r['partial_contribution'] is not None: remaining=Decimal(r['partial_contribution'])-net
                # Conservative upfront budget: inbound and incremental preparation/packaging for entire MOQ.
                upfront=inbound+(prep+package)*n; rate=fx(q['fx_eur_per_currency'])
                if rate is not None and q['fx_observed_at'] is not None and now-timestamp(q['fx_observed_at'])<=timedelta(hours=24) and r['cash_required_eur'] is not None:
                    extra_upfront=ceil((upfront+rounded(upfront*vat/100))*rate); combined=Decimal(r['cash_required_eur'])+extra_upfront
                    if combined>Decimal(r['available_eur']): local.append('FULFILMENT_UPFRONT_BUDGET_EXCEEDED')
                else: local.append('FULFILMENT_BUDGET_UNKNOWN')
            if a['engine']=='FBA_LAUNCH' and m=='FBM': local.append('FBA_LAUNCH_FBM_REVIEW')
            if remaining is not None and remaining<=0: local.append('NONPOSITIVE_AFTER_FULFILMENT')
            hard=any(x in local for x in ('FULFILMENT_UPFRONT_BUDGET_EXCEEDED','NONPOSITIVE_AFTER_FULFILMENT'))
            decision='Rejected' if r['decision']=='Rejected' or hard else 'Review' if r['decision']!='Synthetic partial candidate' or local or remaining is None else 'Synthetic fulfilment candidate'
            result.append(dict(**{k:r[k] for k in ('supplier_ref','offer_ref','target_asin','market','engine','currency','marketplace','category','net_revenue','fee_net','net_landed_per_pack','partial_contribution','cash_required_eur','available_eur')},method=m,tier=tier,tier_charge=fmt(charge),fulfilment_fee_vat=fmt(tax),fulfilment_vat_recoverable=fmt(recovered),fulfilment_cash_per_pack=fmt(cash),fulfilment_net_per_pack=fmt(net),remaining_contribution=fmt(remaining),incremental_upfront_eur=fmt(extra_upfront),combined_upfront_eur=fmt(combined),upstream_decision=r['decision'],decision=decision,reasons=sorted(set(flags+local)),**SAFETY))
    comparison=[]
    for key in known:
        eligible=[r for r in result if (r['supplier_ref'],r['offer_ref'])==key and r['decision']=='Synthetic fulfilment candidate']
        best=max((Decimal(r['remaining_contribution']) for r in eligible),default=None)
        comparison.append(dict(supplier_ref=key[0],offer_ref=key[1],eligible_methods=[r['method'] for r in eligible],preferred_methods=[r['method'] for r in eligible if Decimal(r['remaining_contribution'])==best],comparison_complete=len(eligible)==len(methods)))
    return dict(phase='3.4B',mode='SYNTHETIC_OFFLINE_ONLY',market=a['market'],engine=a['engine'],currency=a['currency'],rows=result,comparisons=comparison,counts=dict(Counter(r['decision'] for r in result)),duplicate_quotes=duplicates,conflicting_quotes=len(conflicts),**SAFETY)

def fulfilment_fixture(ctx, sale, logistics):
    methods=('FBA','FBM') if sale['marketplace']=='AMAZON' else ('FBM',); base={k:sale[k] for k in ('market','currency','marketplace')}; schedules=[]; extras=[]
    for m in methods:
        schedules.append(dict(**base,method=m,scope='SYNTHETIC_FULFILMENT_SCHEDULE',observed_at=ctx['observed_at'],effective_from='2026-11-01T00:00:00Z',effective_until='2026-12-01T00:00:00Z',tiers=[dict(name='FIXTURE_SMALL',max_dims_mm=[100,150,200],max_weight_g=500,charge='3.00' if m=='FBA' else '4.00'),dict(name='FIXTURE_LARGE',max_dims_mm=[260,340,450],max_weight_g=12000,charge='5.00' if m=='FBA' else '6.00')]))
        for q in logistics:
            n=q['moq_packs']; extras.append(dict(**base,method=m,scope='SYNTHETIC_INCREMENTAL_FULFILMENT',cost_basis='INCREMENTAL_AFTER_LANDED_ONLY',supplier_ref=q['supplier_ref'],offer_ref=q['offer_ref'],target_asin=q['target_asin'],observed_at=ctx['observed_at'],inbound_batch_net=fmt(Decimal(n)*Decimal('.30')) if m=='FBA' and n is not None else '0' if m=='FBM' else None,incremental_prep_net='0.20' if m=='FBA' else '0',packaging_net='0' if m=='FBA' else '0.40',handling_net='0' if m=='FBA' else '0.30',surcharge_net='0' if m=='FBA' else '0.10',vat_percent='23' if base['market']=='IE' else '20',vat_recovery_percent='100'))
    return schedules,extras

def demo():
    cases={}
    for name,market,engine,channel in [('irish_amazon','IE','RESELLING','AMAZON'),('uk_fba','UK','FBA_LAUNCH','AMAZON'),('irish_ebay','IE','RESELLING','EBAY'),('missing_schedule','IE','RESELLING','AMAZON'),('missing_cost','IE','RESELLING','AMAZON'),('tight_budget','IE','RESELLING','AMAZON'),('large_parcel','IE','RESELLING','AMAZON'),('low_price','IE','RESELLING','AMAZON')]:
        r,c=fixtures(market,engine); q=logistics_fixture(c); s,f=financial_fixture(c,channel); schedules,extras=fulfilment_fixture(c,s,q); kw={}
        if name=='missing_schedule': schedules=schedules[1:]
        if name=='missing_cost': extras=[dict(e,incremental_prep_net=None) if e['method']=='FBA' else e for e in extras]
        if name=='tight_budget': kw={'budget_eur':'500','reserve_percent':20}
        if name=='large_parcel': q=[dict(x,weight_g=600) for x in q]
        if name=='low_price': s=dict(s,gross_item='8')
        cases[name]=assess(r,sale=s,fee=f,logistics=q,schedules=schedules,extras=extras,**kw,**c)
    return dict(phase='3.4B',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,**SAFETY)
if __name__=='__main__': print(json.dumps(demo(),indent=2,allow_nan=False))
