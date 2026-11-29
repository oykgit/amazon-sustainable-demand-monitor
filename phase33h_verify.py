"""Consolidated synthetic competition verification; no production authorization."""
import json
from collections import Counter
from decimal import Decimal
from itertools import product
from unittest.mock import patch
import phase33a_competition as a
import phase33b_sellers as b
import phase33c_brands as c
import phase33d_reviews as d
import phase33e_suppliers as e
import phase33f_logistics as f
import phase33g_dashboard as g

WEIGHTS={'seller':15,'brand':15,'reviews':15,'matching':15,'reliability':15,'cost_capital':15,'logistics':10}
ZERO=('network_requests','paid_calls','database_writes','verified_opportunities')
FALSE=('live_authorized','purchases_enabled')
DECISIONS={'SYNTHETIC_LOGISTICS_CANDIDATE':'Candidate','REVIEW_REQUIRED':'Review','SYNTHETIC_REJECT':'Rejected'}
FILTERS=list(product(('All','Candidate','Review','Rejected'),('All','UK','IE'),('All','RESELLING','FBA_LAUNCH'),('All','irish','uk_fba','missing_cost','supplier_failure')))

def safe(r):
    return (r.get('mode')=='SYNTHETIC_OFFLINE_ONLY' and all(type(r.get(k)) is int and r[k]==0 for k in ZERO) and all(r.get(k) is False for k in FALSE) and r.get('production_ready',False) is False and all(v is False for k,v in r.items() if k.endswith(('_verified','_authenticated','_calibrated','_performed'))))

def evaluate(reports, dashboard):
    checks={}
    def ck(name,fn):
        try: checks[name]=bool(fn())
        except (KeyError,TypeError,ValueError,ArithmeticError,AttributeError,IndexError): checks[name]=False
    A,B,C,D,E,F=[r['cases'] for r in reports]; rows=dashboard['rows']
    key=lambda r:(r['supplier_ref'],r['offer_ref'])
    scope=lambda r:(r['scenario'],*key(r))
    source={(s,*key(o)):(v,o) for s,v in F.items() for o in v['offers']}
    ck('phase_sequence',lambda:[r['phase'] for r in reports]==['3.3'+x for x in 'ABCDEF'])
    ck('structure_selection',lambda:all(A[k]['selected_count']==15 and len({x['asin'] for x in A[k]['listings']})==15 and all(x['placement']=='ORGANIC' for x in A[k]['listings']) for k in ('complete_uk','mixed_ie')))
    ck('structure_review',lambda:all(A[k]['status']=='REVIEW_REQUIRED' for k in ('missing','sparse','stale','conflict')))
    ck('seller_concentration',lambda:B['distributed_uk']['listing_hhi']==666.67 and B['concentrated']['listing_hhi']==4666.67 and B['concentrated']['status']=='REVIEW_REQUIRED')
    ck('seller_missing_evidence',lambda:B['listing_estimates_only']['qualifying_seller_count'] is None and B['missing_seller']['listing_hhi'] is None)
    ck('seller_thresholds',lambda:all(B[k]['status']=='SYNTHETIC_REJECT' for k in ('weak_seller_units','low_price')))
    ck('brand_overlap',lambda:C['overlap']['major_or_amazon_count']==C['overlap']['major_brand_count']+C['overlap']['amazon_retail_count']-C['overlap']['major_amazon_overlap']==5)
    ck('owner_concentration',lambda:C['grouped_ownership']['owner_hhi']==10000 and C['grouped_ownership']['status']=='REVIEW_REQUIRED')
    ck('brand_thresholds',lambda:C['major_dominated']['status']==C['low_private_fba']['status']=='SYNTHETIC_REJECT' and C['low_private_fba']['private_label_fba_count']==7)
    ck('review_thresholds',lambda:D['open_landscape']['review_landscape']=='PASS' and D['soft_cap']['review_landscape']=='SOFT_PASS' and all(D[k]['status']=='SYNTHETIC_REJECT' for k in ('high_reviews','high_ratings')))
    ck('review_missing',lambda:all(D[k]['status']=='REVIEW_REQUIRED' for k in ('missing_visual','missing_complaints')))
    ck('upstream_rejections',lambda:C['upstream_rejection']['status']==D['upstream_reject']['status']=='SYNTHETIC_REJECT')
    ck('duplicate_supplier',lambda:E['duplicate']['duplicate_offers']==1 and E['duplicate']['offers']==E['irish_reselling']['offers'])
    ck('fba_manufacturing_gate',lambda:not any(x['decision']=='Candidate' for x in rows if x['engine']=='FBA_LAUNCH') and all(o['status']!='SYNTHETIC_SOURCING_CANDIDATE' for o in E['uk_fba']['offers']))
    ck('source_scope',lambda:len(rows)==len({scope(x) for x in rows})==len(source)==24 and {scope(x) for x in rows}==set(source))
    ck('source_decisions',lambda:all(x['decision']==DECISIONS[source[scope(x)][1]['status']] for x in rows))
    ck('source_financials',lambda:all(all(x[k]==o[k] for k in ('cash_required_eur','net_landed_per_pack','parcel_screen','currency')) and x['available_eur']==v['available_eur'] and (x['market'],x['engine'])==(v['market'],v['engine']) for x in rows for v,o in [source[scope(x)]]))
    ck('score_weights',lambda:dashboard['weights']==g.WEIGHTS==WEIGHTS and sum(WEIGHTS.values())==100)
    ck('score_components',lambda:all(set(x['components'])==set(WEIGHTS) and all(v is None or type(v) is int and 0<=v<=WEIGHTS[k] for k,v in x['components'].items()) for x in rows))
    ck('score_arithmetic',lambda:all(x['score']==(sum(v for v in x['components'].values() if v is not None) if any(v is not None for v in x['components'].values()) else None) for x in rows))
    ck('coverage_arithmetic',lambda:all(x['component_coverage_points']==sum(WEIGHTS[k] for k,v in x['components'].items() if v is not None) for x in rows))
    ck('candidate_gate',lambda:all(x['score']>=70 and x['component_coverage_points']==100 and not x['reasons'] and Decimal(x['cash_required_eur'])<=Decimal(x['available_eur']) and x['stage_statuses']=={'structure':'SYNTHETIC_STRUCTURE_READY','seller':'SYNTHETIC_SCREENING_CANDIDATE','brand':'SYNTHETIC_SCREENING_CANDIDATE','reviews':'SYNTHETIC_SCREENING_CANDIDATE','matching':'SYNTHETIC_SOURCING_CANDIDATE','logistics':'SYNTHETIC_LOGISTICS_CANDIDATE'} for x in rows if x['decision']=='Candidate'))
    ck('budget_rejections',lambda:all(x['decision']=='Rejected' and 'BUDGET_EXCEEDED' in x['reasons'] for x in rows if x['cash_required_eur'] is not None and Decimal(x['cash_required_eur'])>Decimal(x['available_eur'])))
    ck('rejection_priority',lambda:all(x['decision']=='Rejected' for x in rows if 'SYNTHETIC_REJECT' in x['stage_statuses'].values()))
    ck('review_priority',lambda:all(x['decision']!='Candidate' for x in rows if 'REVIEW_REQUIRED' in x['stage_statuses'].values()))
    ck('decision_totals',lambda:dashboard['counts']==dict(Counter(x['decision'] for x in rows))=={'Candidate':7,'Review':8,'Rejected':9} and dashboard['assessed']==24)
    ck('decision_order',lambda:rows==sorted(rows,key=lambda x:({'Candidate':0,'Review':1,'Rejected':2}[x['decision']],-(x['score'] or 0),x['scenario'],*key(x))))
    ck('filters',lambda:all(g.filtered(dashboard,*args)==[x for x in rows if all(v=='All' or x[k]==v for k,v in zip(('decision','market','engine','scenario'),args))] for args in FILTERS))
    ck('market_currency',lambda:all(x['currency']=={'IE':'EUR','UK':'GBP'}[x['market']] for x in rows))
    ck('vat_cash_separation',lambda:all(Decimal(o['cash_total'])-Decimal(o['net_landed_total'])==15 for v,o in source.values() if o['cash_total'] is not None))
    ck('fx_conversion',lambda:all(Decimal(o['cash_required_eur'])==Decimal(o['cash_total'])*(Decimal('1.20') if v['market']=='UK' else 1) for v,o in source.values() if o['cash_required_eur'] is not None))
    ck('offline_flags',lambda:all(safe(x) for x in [dashboard,*[dict(mode=dashboard['mode'],**r) for r in rows],*[v for r in reports for v in r['cases'].values()]]) and all(r['production_ready'] is False for r in reports))
    return checks

def verify():
    with patch('socket.socket.connect',side_effect=RuntimeError('Offline connection blocked')),patch('socket.socket.connect_ex',side_effect=RuntimeError('Offline connection blocked')),patch('socket.getaddrinfo',side_effect=RuntimeError('Offline DNS blocked')):
        reports=[m.demo() for m in (a,b,c,d,e,f)]; dashboard=g.research(); checks=evaluate(reports,dashboard)
        checks['repeatability']=dashboard==g.research()
        # Exercise additional budget, parcel and supplier scope boundaries on actual integrated modules.
        rows,ctx=e.fixtures(); q=f.logistics_fixture(ctx)
        small=g.assess(rows,logistics=q,budget_eur='500',reserve_percent=50,**ctx)
        checks['budget_boundary']=all(x['decision']=='Rejected' for x in small['rows'] if x['supplier_ref']=='FIX-SUP3')
        oversized=g.assess(rows,logistics=[dict(q[0],weight_g=12001)]+q[1:],**ctx)
        checks['oversized_reselling']=any(x['supplier_ref']=='FIX-SUP1' and x['decision']=='Review' and 'PARCEL_OUTSIDE_ENVELOPE' in x['reasons'] for x in oversized['rows'])
        u,k=e.fixtures('UK','FBA_LAUNCH'); z=f.logistics_fixture(k)
        oversized=g.assess(u,logistics=[dict(z[0],weight_g=12001)]+z[1:],**k)
        checks['oversized_fba']=any(x['supplier_ref']=='FIX-SUP1' and x['decision']=='Rejected' and 'PARCEL_OUTSIDE_ENVELOPE' in x['reasons'] for x in oversized['rows'])
        # Distinct synthetic target, same niche; verify report scope follows the supplied target.
        ident=dict(ctx['target']['identity'],brand=rows[1]['brand'],model='X2'); alt=dict(ctx,target=dict(asin=rows[1]['asin'],identity=ident),offers=[dict(o,identity=dict(ident,pack_count=o['identity']['pack_count'])) for o in ctx['offers']]); altq=f.logistics_fixture(alt)
        alt_report=g.assess(rows,logistics=altq,**alt)
        checks['alternate_target_scope']=all(x['target_asin']==alt['target']['asin'] for x in alt_report['rows']) and alt['target']['asin']!=ctx['target']['asin']
    return dict(phase='3.3H',mode='OFFLINE_CONSOLIDATED',status='PASS' if all(checks.values()) else 'FAIL',checks=checks,checks_passed=sum(checks.values()),checks_total=len(checks),underlying_scenarios=sum(len(r['cases']) for r in reports),dashboard_assessments=dashboard['assessed'],dashboard_counts=dashboard['counts'],filter_combinations=len(FILTERS),production_ready=False,live_authorized=False,purchases_enabled=False,verified_opportunities=0,remaining=['authorized live provider access','authenticated supplier and competition evidence','real manufacturing feasibility','production dashboard and unattended execution','portfolio capital allocation','fully loaded profitability'])

if __name__=='__main__':
    result=verify(); print(json.dumps(result,indent=2)); raise SystemExit(0 if result['status']=='PASS' else 1)
