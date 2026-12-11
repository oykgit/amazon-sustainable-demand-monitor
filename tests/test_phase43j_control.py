import pytest
from phase43j_control import claim_decision, evaluate, pg_config
from phase43i_readiness import FLAGS


def run(i=2, event='schedule', attempt=1, day='2026-12-11'):
    return dict(id=i, run_number=i,event=event,run_attempt=attempt,created_at=day+'T07:23:00Z')

@pytest.mark.parametrize('current,runs,expected',[(run(),[run()],'SCHEDULED_REGRESSION'),(run(),[run(),run(1)],'HOLD'),(run(),[run(),run(1,day='2026-12-10')],'SCHEDULED_REGRESSION'),(run(),[],'HOLD'),(run(attempt=2),[run()],'HOLD'),(run(event='workflow_dispatch'),[],'MANUAL_REGRESSION'),(run(),[run(),run(3)],'SCHEDULED_REGRESSION'),(run(),[run(),run(1,event='workflow_dispatch')],'SCHEDULED_REGRESSION'),(run(event='push'),[],'HOLD')])
def test_claim(current,runs,expected): assert claim_decision(current,runs)==expected

@pytest.mark.parametrize('child,rc,minimum,pg,unsafe,expected',[('',0,1,'1',False,'PASS'),('<skipped/>',0,1,'1',False,'BLOCKED'),('<failure/>',0,1,'1',False,'BLOCKED'),('<error/>',0,1,'1',False,'BLOCKED'),('',1,1,'1',False,'BLOCKED'),('',0,2,'1',False,'BLOCKED'),('',0,1,'0',False,'BLOCKED'),('',0,1,'1',True,'BLOCKED')])
def test_gate(tmp_path,child,rc,minimum,pg,unsafe,expected):
    path=tmp_path/'r.xml'; path.write_text(f'<testsuite tests="1" failures="{int("failure" in child)}" errors="{int("error" in child)}" skipped="{int("skipped" in child)}"><testcase classname="tests.test_phase43h_operations" name="test_pg_enhanced">{child}</testcase></testsuite>')
    env={k:'false' for k in FLAGS}; env['PHASE40F_LOCAL_PG']=pg
    if unsafe: env['KEEPA_API_KEY']='dummy'
    assert evaluate(path,env,rc,minimum)['status']==expected


def test_missing_xml(tmp_path): assert evaluate(tmp_path/'missing',{},0,1)['status']=='BLOCKED'


def test_pg_config(tmp_path):
    p=tmp_path/'w.yml'; p.write_text('jobs:\n  test:\n    services:\n      postgres:\n        image: postgres:16\n        env:\n          POSTGRES_USER: test\n          POSTGRES_PASSWORD: local_test_only\n          POSTGRES_DB: test\n        ports: ["5432:5432"]\n')
    assert pg_config(p)==('postgres:16',{'POSTGRES_USER':'test','POSTGRES_PASSWORD':'local_test_only','POSTGRES_DB':'test'},'5432:5432')
    p.write_text('jobs: {}');
    with pytest.raises(ValueError): pg_config(p)


def test_subtest_reconciliation(tmp_path):
    p=tmp_path/'r.xml'
    p.write_text('<testsuite tests="3" failures="0" errors="0" skipped="0"><testcase classname="tests.test_phase43h_operations" name="test_pg_enhanced"/></testsuite>')
    env={k:'false' for k in FLAGS}; env['PHASE40F_LOCAL_PG']='1'
    assert evaluate(p,env,0,1)['status']=='BLOCKED'
    assert evaluate(p,env,0,1,'1 passed, 2 subtests passed in 1s')['status']=='PASS'
    assert evaluate(p,env,0,1,'1 passed, 3 subtests passed in 1s')['status']=='BLOCKED'


def test_legacy_skip_exact_match(tmp_path):
    import xml.etree.ElementTree as ET
    from phase43j_control import LEGACY_SKIPS
    key,reason=next(iter(LEGACY_SKIPS.items()))
    root=ET.Element('testsuite',tests='2',failures='0',errors='0',skipped='1')
    ET.SubElement(root,'testcase',classname='tests.test_phase43h_operations',name='test_pg_enhanced')
    c=ET.SubElement(root,'testcase',classname=key[0],name=key[1]); skip=ET.SubElement(c,'skipped',message=reason)
    p=tmp_path/'r.xml'; ET.ElementTree(root).write(p)
    env={k:'false' for k in FLAGS}; env.update(PHASE40F_LOCAL_PG='1',GITHUB_EVENT_NAME='workflow_dispatch')
    r=evaluate(p,env,0,1); assert r['status']=='PASS' and r['legacy_postgres_validation_deferred']
    assert evaluate(p,dict(env,GITHUB_EVENT_NAME='schedule'),0,1)['status']=='BLOCKED'
    skip.set('message','different'); ET.ElementTree(root).write(p)
    assert evaluate(p,env,0,1)['status']=='BLOCKED'
