import datetime as dt
import json
import urllib.error
import pytest
from phase43k_observer import UTC, due_days, classify, bounded_read, observe, verify_evidence
from phase43i_readiness import FLAGS

DAY=dt.date(2026,12,12)
NOW=dt.datetime(2026,12,12,11,tzinfo=UTC)
RUN={'id':123,'event':'schedule','created_at':'2026-12-12T07:24:00Z','run_attempt':1,'status':'completed','conclusion':'success','head_sha':'abc'}
ENV={**dict.fromkeys(FLAGS,'false'),'PHASE40F_LOCAL_PG':'1','GITHUB_REPOSITORY':'owner/repo','GH_TOKEN':'test'}

def test_due_before_grace(): assert due_days(NOW.replace(hour=10,minute=42),DAY)==[]
def test_due_after_grace(): assert due_days(NOW,DAY)==[DAY]
def test_two_day_bound(): assert due_days(NOW+dt.timedelta(days=10),DAY)==[DAY+dt.timedelta(days=9),DAY+dt.timedelta(days=10)]
def test_future_start(): assert due_days(NOW,DAY+dt.timedelta(days=1))==[]
@pytest.mark.parametrize('runs,complete,expected',[( [],True,'MISSED'),([],False,'HISTORY_INCOMPLETE'),([RUN,RUN],True,'DUPLICATE_HISTORY_REVIEW'),([dict(RUN,event='workflow_dispatch')],True,'MISSED'),([dict(RUN,run_attempt=2)],True,'RERUN_REVIEW'),([dict(RUN,status='in_progress')],True,'IN_PROGRESS'),([dict(RUN,conclusion='failure')],True,'FAILED_OR_UNCERTAIN'),([RUN],True,'EVIDENCE_REQUIRED')])
def test_classify(runs,complete,expected): assert classify(DAY,runs,complete)[0]==expected

def test_retry_success():
    calls=[]; events=[]; delays=[]
    def op():
        calls.append(1)
        if len(calls)<3: raise urllib.error.HTTPError('https://api.github.com',503,'',{},None)
        return 'ok'
    assert bounded_read(op,events,delays.append)=='ok'
    assert delays==[30,60] and len(events)==2

def test_no_retry_403():
    def op(): raise urllib.error.HTTPError('https://api.github.com',403,'',{},None)
    with pytest.raises(urllib.error.HTTPError): bounded_read(op,[],lambda _: pytest.fail('retry forbidden'))

def test_retry_after_too_long():
    def op(): raise urllib.error.HTTPError('https://api.github.com',429,'',{'Retry-After':'120'},None)
    with pytest.raises(urllib.error.HTTPError): bounded_read(op,[],lambda _: pytest.fail('retry forbidden'))

def test_retry_exhausted():
    delays=[]
    def op(): raise urllib.error.HTTPError('https://api.github.com',503,'',{},None)
    with pytest.raises(urllib.error.HTTPError): bounded_read(op,[],delays.append)
    assert delays==[30,60]

@pytest.mark.parametrize('valid,status',[(True,'PASS'),(False,'REVIEW_REQUIRED')])
def test_observer(valid,status):
    r=observe(NOW,DAY,ENV,lambda *a:([RUN],True),lambda *a:valid)
    assert r['status']==status and r['actual_scheduled_pass_observed']==valid and not r['production_ready']

def test_observer_wait(): assert observe(NOW.replace(hour=8),DAY,ENV,lambda *a:pytest.fail('early network call'))['status']=='WAITING_FOR_FIRST_DUE_RUN'
def test_observer_unsafe():
    with pytest.raises(ValueError): observe(NOW,DAY,dict(ENV,KEEPA_API_KEY='x'))
def test_observer_missed(): assert observe(NOW,DAY,ENV,lambda *a:([],True))['days'][0]['status']=='MISSED'
def test_observer_api_error():
    def op(*a): raise OSError('offline')
    assert observe(NOW,DAY,ENV,op)['days'][0]['status']=='OBSERVATION_UNAVAILABLE'

def test_evidence_manual_rejected(tmp_path):
    (tmp_path/'phase43j-readiness-report.json').write_text(json.dumps({'run_id':'123','event':'workflow_dispatch'}))
    (tmp_path/'phase43j-claim.json').write_text(json.dumps({'run_id':'123','decision':'MANUAL_REGRESSION'}))
    assert not verify_evidence(tmp_path,RUN,ENV)

def test_evidence_replay(tmp_path):
    import xml.etree.ElementTree as ET
    suite=ET.Element('testsuite',tests='104',failures='0',errors='0',skipped='0')
    ET.SubElement(suite,'testcase',classname='tests.test_phase43h_operations',name='test_pg_enhanced')
    for n in range(103): ET.SubElement(suite,'testcase',classname='tests.fixture',name=str(n))
    ET.ElementTree(suite).write(tmp_path/'phase43j-tests.xml')
    (tmp_path/'phase43j-pytest.log').write_text('104 passed in 1.0s')
    from phase43j_control import evaluate
    report=evaluate(tmp_path/'phase43j-tests.xml',dict(ENV,GITHUB_EVENT_NAME='schedule',GITHUB_RUN_ID='123',GITHUB_SHA='abc'),0,104,'104 passed in 1.0s')
    (tmp_path/'phase43j-readiness-report.json').write_text(json.dumps(report))
    (tmp_path/'phase43j-claim.json').write_text(json.dumps({'run_id':'123','decision':'SCHEDULED_REGRESSION'}))
    assert verify_evidence(tmp_path,RUN,ENV)
    report['commit']='wrong'; (tmp_path/'phase43j-readiness-report.json').write_text(json.dumps(report))
    assert not verify_evidence(tmp_path,RUN,ENV)
