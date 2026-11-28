"""Offline Amazon/eBay join. Never fetch, persist or recommend purchases."""
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_CEILING
import json, re
from phase31b_catalogue import normalize_row
from phase31d_offers import process, timestamp, fixture, AS_OF
from phase31e_history import analyse, month_keys
from phase3d_matching import compare_fixture
from phase3c_browse import money, MARKETS

FIELDS={'ref','marketplace','gtin','brand','model','variant','pack_count','condition','price','shipping_quote','availability','buying_option','observed_at'}

def evaluate(sources, offers, history, *, as_of, gbp_to_eur=None):
    now=timestamp(as_of)
    if type(sources) is not list or len(sources)>1000: raise ValueError('INVALID_SOURCE_BATCH')
    if type(offers) is not list or len(offers)>1000: raise ValueError('INVALID_OFFER_BATCH')
    # Run global offer validation first, then isolate each explicit market/ASIN group.
    global_report=process(offers,as_of=as_of)
    hist=analyse(history,as_of=now.date())
    groups={}; invalid_target=False
    for row in offers:
        try:
            cat=normalize_row(row['catalogue']); key=(cat['marketplace'],cat['asin'])
            if not cat['asin']: raise ValueError()
            groups.setdefault(key,[]).append(row)
        except (ValueError,TypeError,KeyError): invalid_target=True
    # Fail closed on any invalid target observation, including newer invalid snapshots.
    blocked=invalid_target or bool(global_report['invalid_count'])
    target_reports={}
    for key, rows in groups.items():
        cats=[normalize_row(r['catalogue']) for r in rows]
        if any(c!=cats[0] for c in cats): continue
        rep=process(rows,as_of=as_of)
        # Global catalogue conflict screening must not be bypassed by group isolation.
        if any(g['excluded'].get('CATALOGUE_NOT_CANDIDATE') for g in global_report['groups']): blocked=True
        if len(rep['groups'])==1: target_reports[key]=(cats[0],rep['groups'][0])
    if len(sources)*len(target_reports)>10000: raise ValueError('PAIR_BUDGET_EXCEEDED')
    if gbp_to_eur is not None:
        fx=money({'currency':'EUR','value':gbp_to_eur},'EUR')
        if fx is None or fx<=0: raise ValueError('INVALID_FX')
    else: fx=None
    valid={}; quarantined=set(); invalid=duplicates=0
    for s in sources:
        try:
            if type(s) is not dict or set(s)!=FIELDS or type(s['ref']) is not str or not re.fullmatch(r'FIX-[A-Z0-9]{1,24}',s['ref']): raise ValueError()
            if s['marketplace'] not in MARKETS: raise ValueError()
            observed=timestamp(s['observed_at'])
            if observed>now: raise ValueError()
            # Reuse identifier checks even before pairing.
            compare_fixture(s,dict(s))
            key=(s['marketplace'],s['ref'])
            if key in valid:
                if valid[key]==s: duplicates+=1
                else: quarantined.add(key)
            else: valid[key]=s
        except (ValueError,TypeError,KeyError): invalid+=1
    results=[]
    for key,s in sorted(valid.items()):
        for target_key,(cat,g) in sorted(target_reports.items()):
            m=compare_fixture(s,dict(cat,condition='NEW'))
            reasons=list(m['conflicts']+m['missing_evidence'])
            if key in quarantined: reasons.append('SOURCE_CONFLICT')
            if invalid: reasons.append('SOURCE_BATCH_INVALID')
            if blocked: reasons.append('TARGET_BATCH_QUARANTINED')
            if (now-timestamp(s['observed_at'])).total_seconds()>86400: reasons.append('SOURCE_STALE')
            if s['availability']!='IN_STOCK' or s['buying_option']!='FIXED_PRICE': reasons.append('SOURCE_NOT_ELIGIBLE')
            cost=m['asking_price_plus_shipping']; revenue=g['minimum'] if g['comparable_offers'] else None
            if cost is None: reasons.append('SOURCE_COST_UNKNOWN')
            if revenue is None: reasons.append('TARGET_PRICE_UNKNOWN')
            if g['featured_status']=='CONFLICT' or g['excluded'].get('OFFER_CONFLICT'): reasons.append('TARGET_OFFER_CONFLICT')
            series=[r for r in hist['series'] if (r['market'],r['asin'])==target_key]
            coverage={r['series']:r['observed_months'] for r in series}
            if hist['invalid_count'] or hist['conflicting_dates'] or any(coverage.get(k)!=12 for k in ('NEW','RANK','OFFERS','STOCK')): reasons.append('HISTORY_INCOMPLETE_OR_CONFLICTED')
            cross=s['marketplace']!=target_key[0]
            if cross: reasons.append('CROSS_BORDER_COSTS_UNVERIFIED')
            spread=None; source_eur=None
            if cost is not None and revenue is not None and not cross and not reasons:
                spread=str(Decimal(revenue)-Decimal(cost))
            if cross and cost is not None and fx is not None and reasons==['CROSS_BORDER_COSTS_UNVERIFIED']:
                source_eur=str((Decimal(cost)*(fx if s['marketplace']=='UK' else Decimal(1))).quantize(Decimal('.01'),rounding=ROUND_CEILING))
            status='REJECT_CONFLICT' if m['conflicts'] else 'REVIEW_REQUIRED' if reasons else 'NON_POSITIVE_SPREAD' if Decimal(spread)<=0 else 'SCREENING_CANDIDATE'
            results.append(dict(source_market=s['marketplace'],target_market=target_key[0],status=status,reasons=sorted(set(reasons)),source_currency=m['source_currency'],target_currency=g['currency'],acquisition_subtotal=cost,minimum_delivered_price=revenue,illustrative_source_eur=source_eur,pre_fee_same_currency_spread=spread,history_observed_months=coverage,identity_verified=False,profitability_verified=False,demand_verified=False))
    return dict(phase='3.1F',mode='SYNTHETIC_OFFLINE_ONLY',status='COMPLETE',source_inputs=len(sources),invalid_sources=invalid,duplicates_removed=duplicates,source_conflicts=len(quarantined),target_batch_quarantined=blocked,pairs=len(results),counts=dict(Counter(r['status'] for r in results)),results=results,network_requests=0,paid_calls=0,database_writes=0,live_authorized=False,purchases_enabled=False,verified_opportunities=0)

def fixtures():
    a=fixture(); cat=a['catalogue']; source=dict(ref='FIX-SOURCE1',marketplace='UK',gtin=cat['gtin'],brand=cat['brand'],model=cat['model'],variant=cat['variant'],pack_count=1,condition='NEW',price={'currency':'GBP','value':'12.00'},shipping_quote={'currency':'GBP','value':'2.00'},availability='IN_STOCK',buying_option='FIXED_PRICE',observed_at=AS_OF)
    history=[]
    for k in month_keys(date(2026,11,28),12):
        for kind,series,value,currency in [('PRICE','NEW','20.00','GBP'),('SALES_RANK','RANK',1000,None),('OFFER_COUNT','OFFERS',3,None),('AVAILABILITY','STOCK','IN_STOCK',None)]:
            history.append(dict(market='UK',asin=cat['asin'],date=k+'-15',kind=kind,series=series,value=value,currency=currency))
    return [source,dict(source),dict(source,ref='FIX-SOURCE2',pack_count=2),dict(source,ref='FIX-SOURCE3',shipping_quote=None),dict(source,ref='FIX-SOURCE4',price={'currency':'GBP','value':'25.00'})],[a],history

def demo(): return evaluate(*fixtures(),as_of=AS_OF)
if __name__=='__main__': print(json.dumps(demo(),indent=2))
