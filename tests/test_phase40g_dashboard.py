import json
from copy import deepcopy
from pathlib import Path
import pytest
import phase40g_dashboard as g

@pytest.fixture(scope='module')
def inputs(): return g.enrichment_report(),g.demonstration()

@pytest.fixture(scope='module')
def report(): return g.report()

def test_counts(report):
    assert report['counts']=={'REJECTED':9} and report['queue_counts']=={'WAITING':9}
    assert report['discovery']=={'keyword_routes':72,'product_assessments':20,'niche_routes':8,'reselling_counts':{'ENRICHMENT_QUEUE':8,'REJECTED':12,'REVIEW_REQUIRED':4},'launch_counts':{'ENRICHMENT_QUEUE':1,'REJECTED':4,'REVIEW_REQUIRED':3}}
    assert json.loads(json.dumps(report,allow_nan=False))==report

def test_join(inputs):
    e,q=inputs; r=g.combine(e,q)
    assert len({x['id'] for x in r['rows']})==9
    for a in e['assessments']:
        x=next(x for x in r['rows'] if x['id']==g.identity(a)[0]); b=a['financial']['baseline']
        assert (x['linked_price'],x['baseline_contribution'],x['baseline_gap_eur'])==(a['linked_price'],b['unit_contribution'],b['funding_gap_eur'])
        assert x['decision']==a['status'] and x['reasons']==a['reasons']

@pytest.mark.parametrize('kw,n',[({},9),({'market':'IE'},4),({'market':'UK'},5),({'engine':'RESELLING'},8),({'engine':'FBA_LAUNCH'},1),({'decision':'REJECTED'},9),({'decision':'REVIEW_REQUIRED'},0),({'state':'WAITING'},9),({'state':'LEASED'},0),({'state':'PAUSED'},0),({'market':'IE','engine':'FBA_LAUNCH'},0),({'market':'UK','engine':'RESELLING'},4)])
def test_filters(report,kw,n): assert len(g.filtered(report,**kw))==n

@pytest.mark.parametrize('kw',[{'market':'US'},{'engine':'unknown'},{'decision':'Candidate'},{'state':'unknown'}])
def test_invalid_filter(report,kw):
    with pytest.raises(ValueError):g.filtered(report,**kw)

@pytest.mark.parametrize('kind',['unsafe','nested_unsafe','missing_safety','wrong_mode','neon','refresh','duplicate_assessment','duplicate_queue','missing_queue','wrong_id','wrong_currency','promoted','wrong_state','wrong_attempts','wrong_date','wrong_result','wrong_price','wrong_counts','usage_limit','usage_duplicate','claim_count','ingest_count'])
def test_tampering(inputs,kind):
    e,q=deepcopy(inputs); a=e['assessments'][0]; t=q['queue'][0]
    if kind=='unsafe':e['purchases_enabled']=True
    if kind=='nested_unsafe':a['history'][0]['network_requests']=1
    if kind=='missing_safety':del q['paid_calls']
    if kind=='wrong_mode':q['mode']='LIVE'
    if kind=='neon':q['neon_writes']=1
    if kind=='refresh':q['provider_refresh_executed']=True
    if kind=='duplicate_assessment':e['assessments'].append(a)
    if kind=='duplicate_queue':q['queue'].append(t)
    if kind=='missing_queue':q['queue'].pop()
    if kind=='wrong_id':t['id']='wrong'
    if kind=='wrong_currency':a['currency']='USD'
    if kind=='promoted':a['status']='Candidate'
    if kind=='wrong_state':t['state']='unknown'
    if kind=='wrong_attempts':t['attempts']=True
    if kind=='wrong_date':t['due']='2027-01-28'
    if kind=='wrong_result':t['last_result']='REVIEW_REQUIRED'
    if kind=='wrong_price':a['linked_price']='999'
    if kind=='wrong_counts':e['counts']={}
    if kind=='usage_limit':q['simulated_usage'][0]['units']=6
    if kind=='usage_duplicate':q['simulated_usage'].append(q['simulated_usage'][0])
    if kind=='claim_count':q['next_day_claims']=6
    if kind=='ingest_count':q['repeat']['duplicates']=8
    with pytest.raises(ValueError):g.combine(e,q)

def test_safety(report):
    g.require_safe(report); assert report['phase40e_completion_required'] and len(report['outstanding_gates'])==5

def test_app_hook():
    s=Path('app.py').read_text(); assert s.count('render_discovery_dashboard(st)')==1 and 'navigation_band(TERTIARY_NAV' in s and 'render_profitability_assessment(st)' in s

def test_streamlit():
    pytest.importorskip('streamlit')
    from streamlit.testing.v1 import AppTest
    a=AppTest.from_string('import streamlit as st\nfrom phase40g_dashboard import render_preview\nrender_preview(st)').run(timeout=60)
    assert not a.exception and len(a.dataframe[0].value)==9
    a.selectbox[0].select('IE').run(timeout=60)
    assert not a.exception and len(a.dataframe[0].value)==4
    a.selectbox[1].select('FBA_LAUNCH').run(timeout=60)
    assert not a.exception and len(a.dataframe[0].value)==0

def test_postgres():
    import os
    if os.getenv('PHASE40F_LOCAL_PG')!='1':pytest.skip('Disposable PostgreSQL required')
    r=g.report(postgres=True); local=g.report(); assert r['queue_mode']=='DISPOSABLE_POSTGRES_ONLY'
    assert r['rows']==local['rows'] and r['usage']==local['usage'] and r['discovery']==local['discovery']

def test_offline_network(monkeypatch):
    import socket
    def blocked(*a,**k): raise AssertionError('Network attempted')
    monkeypatch.setattr(socket,'socket',blocked);monkeypatch.setattr(socket,'getaddrinfo',blocked)
    assert g.report()['verified_opportunities']==0
