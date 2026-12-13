import json
import xml.etree.ElementTree as ET
import pytest
import phase43k_external as e
from phase43i_readiness import FLAGS
from phase43j_control import evaluate, LEGACY_SKIPS
from phase43k_observer import verify_external_evidence, observe
from test_phase43k_external import DAY, run_for, env_for, api_for
import datetime as dt


def fixture(tmp_path, skip=False):
    env={**env_for(), **dict.fromkeys(FLAGS,'false'),'PHASE40F_LOCAL_PG':'1','GH_TOKEN':'test'}
    run=run_for(); claim=e.claim_external(e.J_WORKFLOW,env,api_for(run))
    root=ET.Element('testsuite',tests='105' if skip else '104',failures='0',errors='0',skipped='1' if skip else '0')
    ET.SubElement(root,'testcase',classname='tests.test_phase43h_operations',name='test_pg_enhanced')
    for i in range(103): ET.SubElement(root,'testcase',classname='fixture',name=f'test_{i}')
    if skip:
        (cls,name),reason=next(iter(LEGACY_SKIPS.items()))
        ET.SubElement(ET.SubElement(root,'testcase',classname=cls,name=name),'skipped',message=reason)
    xml=tmp_path/'phase43j-tests.xml'; ET.ElementTree(root).write(xml)
    report=evaluate(xml,env,0,104,external=True)
    report.update(trigger_mode='EXTERNAL_SCHEDULED',execution_id=claim['execution_id'],scheduled_date=DAY.isoformat())
    (tmp_path/'phase43j-claim.json').write_text(json.dumps(claim))
    (tmp_path/'phase43j-readiness-report.json').write_text(json.dumps(report))
    (tmp_path/'phase43j-pytest.log').write_text('fixture')
    return env,run,report

def test_replay(tmp_path):
    env,run,report=fixture(tmp_path)
    assert report['status']=='PASS'
    assert verify_external_evidence(tmp_path,run,env)
    result=observe(dt.datetime.combine(DAY,dt.time(11),tzinfo=e.UTC),DAY,env,get_history=lambda *a:([run],True),verify=lambda repo,r,en:verify_external_evidence(tmp_path,r,en),classify_run=e.classify_external)
    assert result['status']=='PASS'

@pytest.mark.parametrize('field,value',[('receipt','0'*64),('run_id','999'),('decision','MANUAL_REGRESSION')])
def test_claim_tampering(tmp_path,field,value):
    env,run,_=fixture(tmp_path); path=tmp_path/'phase43j-claim.json'; data=json.loads(path.read_text()); data[field]=value; path.write_text(json.dumps(data))
    assert not verify_external_evidence(tmp_path,run,env)

@pytest.mark.parametrize('field,value',[('minimum_passed',1),('commercial_reporting_enabled',True),('commit','b'*40),('event','schedule'),('trigger_mode','MANUAL')])
def test_report_tampering(tmp_path,field,value):
    env,run,_=fixture(tmp_path); path=tmp_path/'phase43j-readiness-report.json'; data=json.loads(path.read_text()); data[field]=value; path.write_text(json.dumps(data))
    assert not verify_external_evidence(tmp_path,run,env)

def test_external_cannot_inherit_manual_skips(tmp_path):
    env,run,report=fixture(tmp_path,skip=True)
    assert report['status']=='BLOCKED' and report['unexpected_skips']
    assert not verify_external_evidence(tmp_path,run,env)
    assert evaluate(tmp_path/'phase43j-tests.xml',env,0,104)['status']=='PASS'
