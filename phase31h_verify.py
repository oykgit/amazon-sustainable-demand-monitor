"""Consolidated offline evidence checks; never authorizes production."""
import json
from collections import Counter
from decimal import Decimal
from datetime import date
import phase31a_providers as a
import phase31b_catalogue as b
import phase31c_marketplace as c
import phase31d_offers as d
import phase31e_history as e
import phase31f_matching as f
import phase31g_research as g

def verify():
    reports=[a.report(),b.demo(),c.demo(),d.demo(),e.demo(),f.demo(),g.research()]
    p,cat,m,o,h,match,r=reports
    checks={}
    def check(name,condition): checks[name]=bool(condition)
    check('provider_matrix',len(p['plans'])==80 and len({(x['provider'],x['market'],x['capability'],x['engine']) for x in p['plans']})==80)
    check('provider_safety',all(x['live_authorized'] is False and x['paid_calls']==0 for x in p['plans']))
    check('catalogue_accounting',cat['input_count']==cat['invalid_count']+cat['duplicates_removed']+cat['unique_records'] and sum(cat['counts'].values())==cat['unique_records'])
    check('market_accounting',m['input_count']==m['invalid_count']+m['duplicates_removed']+sum(x['observations'] for x in m['markets'].values()))
    check('currency_separation',m['markets']['UK']['currency']=='GBP' and m['markets']['IE']['currency']=='EUR')
    check('offer_accounting',o['input_count']==o['invalid_count']+o['duplicates_removed']+o['comparable_offers']+o['excluded_count'])
    check('history_accounting',h['input_count']==h['invalid_count']+h['duplicates_removed']+sum(x['observations'] for x in h['series']))
    check('history_12',len(h['series'])==4 and all(x['observed_months']==12 and not x['continuous_coverage_verified'] for x in h['series']))
    sources,offers,history=f.fixtures()
    extended=history+[dict(x,date=str(int(x['date'][:4])-1)+x['date'][4:]) for x in history]
    long=e.analyse(extended,as_of=date.fromisoformat(f.AS_OF[:10]),months=24)
    check('history_24',len(long['series'])==4 and all(x['observed_months']==24 for x in long['series']))
    check('matching_accounting',match['pairs']==len(match['results'])==sum(match['counts'].values())==4)
    check('dashboard_consistency',r['counts']==match['counts'] and [dict(fixture='Comparison '+str(i),**x) for i,x in enumerate(match['results'],1)]==r['rows'])
    check('filters',[len(g.filtered(r,k)) for k in g.FILTERS]==[4,1,1,2])
    candidate=g.filtered(r,'Candidate')
    check('spread_arithmetic',len(candidate)==1 and Decimal(candidate[0]['minimum_delivered_price'])-Decimal(candidate[0]['acquisition_subtotal'])==Decimal(candidate[0]['pre_fee_same_currency_spread'])==Decimal('6.00'))
    check('no_verified_identity',all(x['identity_verified'] is False for x in r['rows']))
    check('repeatable',r==g.research())
    check('all_module_safety',all(all(type(x[k]) is int and x[k]==0 for k in ('network_requests','paid_calls','database_writes','verified_opportunities')) and all(x[k] is False for k in ('live_authorized','purchases_enabled')) for x in reports))
    check('no_profit_or_demand_claim',r['profitability_verified'] is False and r['demand_verified'] is False and h['sales_volume_verified'] is False)
    return dict(phase='3.1H',mode='OFFLINE_CONSOLIDATED',status='PASS' if all(checks.values()) else 'FAIL',checks=checks,checks_passed=sum(checks.values()),checks_total=len(checks),production_ready=False,live_authorized=False,purchases_enabled=False,verified_opportunities=0,remaining=['authorized live provider transport','production storage and restoration approval','live deletion processing','deployed dashboard and scheduled execution','real demand and fully loaded profitability'])

if __name__=='__main__':
    result=verify(); print(json.dumps(result,indent=2)); raise SystemExit(0 if result['status']=='PASS' else 1)
