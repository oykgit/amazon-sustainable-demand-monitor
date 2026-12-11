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
