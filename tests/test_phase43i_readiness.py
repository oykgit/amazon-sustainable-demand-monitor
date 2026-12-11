import pytest
from phase43i_readiness import FLAGS, SECRETS, check_environment, report, reconciliation_preview

@pytest.fixture
def safe(): return dict.fromkeys(FLAGS,'false')

@pytest.mark.parametrize('key',FLAGS)
def test_flags(safe,key):
    safe[key]='true'; assert key in check_environment(safe)

@pytest.mark.parametrize('key',SECRETS)
def test_secret(safe,key):
    safe[key]='dummy'; assert key in check_environment(safe)

@pytest.mark.parametrize('status,expected',[('UNKNOWN','HOLD_FOR_RECONCILIATION'),('IN_FLIGHT','HOLD_FOR_RECONCILIATION'),('CONFIRMED_SUCCESS','NO_ACTION'),('EXPLICIT_TRANSIENT_PREFLIGHT_FAILURE','REVIEW_BOUNDED_RETRY_POLICY')])
def test_reconciliation(status,expected): assert reconciliation_preview(status)==expected

@pytest.mark.parametrize('tests,failures,errors,skipped,code,expected',[(49,0,0,0,0,'PASS'),(48,0,0,0,0,'BLOCKED'),(50,1,0,0,0,'BLOCKED'),(50,0,1,0,0,'BLOCKED'),(50,0,0,1,0,'BLOCKED'),(49,0,0,0,1,'BLOCKED')])
def test_report(tmp_path,safe,tests,failures,errors,skipped,code,expected):
    p=tmp_path/'tests.xml'; p.write_text(f'<testsuites><testsuite tests="{tests}" failures="{failures}" errors="{errors}" skipped="{skipped}"/></testsuites>'); r=report(p,safe,code,49); assert r['status']==expected; assert not r['production_ready']

def test_missing(tmp_path,safe): assert report(tmp_path/'missing',safe,0,49)['status']=='BLOCKED'

def test_missing_flag(safe):
    del safe[FLAGS[0]]; assert check_environment(safe)


@pytest.mark.parametrize('pg,classname,name,expected', [
    ('0','tests.test_phase43h_operations','test_pg_enhanced','PASS'),
    ('1','tests.test_phase43h_operations','test_pg_enhanced','BLOCKED'),
    ('0','tests.test_phase43h_operations','test_other','BLOCKED'),
    ('0','tests.test_phase43i_readiness','test_pg_enhanced','BLOCKED'),
    ('','tests.test_phase43h_operations','test_pg_enhanced','BLOCKED'),
])
def test_scoped_skip(tmp_path,safe,pg,classname,name,expected):
    safe['PHASE40F_LOCAL_PG']=pg
    p=tmp_path/'tests.xml'
    p.write_text(f'<testsuite tests="79" failures="0" errors="0" skipped="1"><testcase classname="{classname}" name="{name}"><skipped/></testcase></testsuite>')
    r=report(p,safe,0,78)
    assert r['status']==expected
    assert r['postgres_validation_deferred']==(expected=='PASS')
    assert not r['production_ready']

def test_duplicate_skip(tmp_path,safe):
    safe['PHASE40F_LOCAL_PG']='0'
    p=tmp_path/'tests.xml'
    case='<testcase classname="tests.test_phase43h_operations" name="test_pg_enhanced"><skipped/></testcase>'
    p.write_text('<testsuite tests="80" failures="0" errors="0" skipped="2">'+case*2+'</testsuite>')
    assert report(p,safe,0,78)['status']=='BLOCKED'
