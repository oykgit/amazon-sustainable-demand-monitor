"""Consolidated offline historical verification, not production authorization."""
import json
from collections import Counter
from decimal import Decimal
from unittest.mock import patch
import phase32a_quality as a
import phase32b_rank as b
import phase32c_sustained as c
import phase32d_seasonality as d
import phase32e_price as e
import phase32f_scoring as f
import phase32g_dashboard as g


def evaluate(reports, dashboard):
    q,r,s,t,p,z=(x['cases'] for x in reports)
    rows=dashboard['rows']; by={x['scenario']:x for x in rows}
    checks={}
    def ck(name, condition): checks[name]=bool(condition)
    ck('quality_dense', all(q[k]['quality_status']=='STRUCTURAL_QUALITY_PASS' for k in ('dense_12','dense_24')))
    ck('quality_sparse',q['sparse_12']['quality_status']=='INSUFFICIENT_EVIDENCE')
    ck('rank_trends',[r[k]['trend'] for k in ('stable','improving','deteriorating')]==['STABLE','IMPROVING','DETERIORATING'])
    ck('rank_anomaly',r['spike']['status']=='REVIEW_VOLATILITY_OR_EXTREMES')
    ck('sustained_candidate',s['stable']['screening_candidate'] is True and s['stable']['qualifying_months']==12)
    ck('sustained_rejections',all(s[k]['status'].startswith('REJECT_') for k in ('weak','declining')))
    ck('benchmark_gate',not s['uncalibrated']['screening_candidate'] and 'NO_CALIBRATED_CATEGORY_BENCHMARK' in s['uncalibrated']['reasons'])
    ck('seasonal_recurrence',t['seasonal']['recurring_peak_months']==['11','12'] and t['seasonal']['status']=='REVIEW_RECURRING_SEASONALITY')
    ck('temporary_peak',t['temporary']['status']=='REVIEW_NON_RECURRING_PEAKS')
    ck('year_on_year',t['declining']['year_on_year_rank_change_pct']==200 and t['improving']['year_on_year_rank_change_pct']==-25)
    ck('price_reference',Decimal(p['declining']['price']['conservative_reference'])==20 and p['declining']['status']=='REJECT_PRICE_DETERIORATION')
    ck('price_volatility','PRICE_VOLATILITY' in p['volatile']['reasons'])
    ck('stockout_risk','REPEATED_STOCKOUT_SAMPLES' in p['stockout']['reasons'] and 'WEAK_AVAILABILITY_MONTH' in p['stockout']['reasons'])
    ck('offer_risk','OFFER_COUNT_VOLATILITY' in p['offer_change']['reasons'])
    ck('score_components',sum(f.WEIGHTS.values())==100 and all(set(x['components'])==set(f.WEIGHTS) and all(v is None or 0<=v<=f.WEIGHTS[k] for k,v in x['components'].items()) and (x['historical_score'] is None or x['historical_score']==round(sum(v or 0 for v in x['components'].values()),2)) for x in z.values()))
    ck('score_depth',z['stable']['historical_score']==85 and z['stable24']['historical_score']==100 and z['stable']['components']['seasonality'] is None)
    ck('hard_rejection',all(z[k]['status']=='REJECT_UPSTREAM_OR_PRICE' and not z[k]['screening_candidate'] for k in ('weak','seasonal','declining_price')) and z['declining_price']['historical_score']==70)
    ck('review_over_score',z['stockout']['historical_score']==95 and z['stockout']['status']=='REVIEW_REQUIRED' and not z['stockout']['screening_candidate'])
    ck('blocked_score',z['sparse']['historical_score'] is None and z['sparse']['status']=='BLOCKED_INSUFFICIENT_EVIDENCE')
    ck('dashboard_source_consistency',len(rows)==len(by)==len(z)==8 and set(by)==set(z) and all(all(by[k].get(field)==value for field,value in v.items()) for k,v in z.items()))
    ck('dashboard_counts',dashboard['counts']==dict(Counter(x['decision'] for x in rows))=={'Candidate':1,'Provisional':1,'Review':2,'Rejected':3,'Blocked':1} and dashboard['assessed']==8)
    ck('decision_priority',[x['scenario'] for x in rows][:3]==['stable24','stable','stockout'])
    ck('filters',all(g.filtered(dashboard,decision,market,engine)==[x for x in rows if (decision=='All' or x['decision']==decision) and (market=='All' or x['market']==market) and (engine=='All' or x['engine']==engine)] for decision in ('All',*g.DECISIONS.values()) for market in ('All','UK','IE') for engine in ('All','RESELLING','FBA_LAUNCH')))
    ck('chart_month_alignment',all(len(x['rank_history'])==len(x['price_history'])==len(x['availability_history'])==(0 if x['decision']=='Blocked' else x['months']) and [i['month'] for i in x['rank_history']]==[i['month'] for i in x['price_history']]==[i['month'] for i in x['availability_history']] for x in rows))
    ck('market_currency',all(x['currency']=={'UK':'GBP','IE':'EUR'}[x['market']] for x in rows) and len({(x['market'],x['engine']) for x in rows})==4)
    cases=[x for report in reports for x in report['cases'].values()]+[dashboard,*rows]
    ck('safety_flags',all(all(type(x.get(k)) is int and x[k]==0 for k in g.ZERO) and all(x.get(k) is False for k in ('live_authorized','purchases_enabled','demand_verified','sales_volume_verified','provider_origin_authenticated')) for x in cases))
    ck('no_verified_claims',all(x.get(k) is False for x in cases for k in ('profitability_verified','category_calibrated','continuous_coverage_verified','seasonality_verified','price_forecast_verified','availability_continuous_verified') if k in x))
    return checks


def verify():
    # Block ordinary socket connections during the rehearsal; not an OS sandbox.
    with patch('socket.socket.connect',side_effect=RuntimeError('Offline socket connection blocked')), patch('socket.socket.connect_ex',side_effect=RuntimeError('Offline socket connection blocked')), patch('socket.getaddrinfo',side_effect=RuntimeError('Offline DNS blocked')):
        reports=[m.demo() for m in (a,b,c,d,e,f)]
        dashboard=g.research()
        checks=evaluate(reports,dashboard)
        checks['repeatability']=dashboard==g.research()
    return dict(phase='3.2H',mode='OFFLINE_CONSOLIDATED',status='PASS' if all(checks.values()) else 'FAIL',checks=checks,checks_passed=sum(checks.values()),checks_total=len(checks),dashboard_counts=dashboard['counts'],production_ready=False,live_authorized=False,purchases_enabled=False,verified_opportunities=0,remaining=['authorized live provider access','authenticated historical evidence and calibration','production storage and deletion processing','deployed dashboard and unattended execution','real demand and fully loaded profitability'])

if __name__=='__main__':
    result=verify(); print(json.dumps(result,indent=2)); raise SystemExit(0 if result['status']=='PASS' else 1)
