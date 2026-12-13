import datetime as dt
import pytest
import phase43k_external as e

DAY = dt.date(2026, 12, 14)
KEY = 'ab' * 32

def run_for(w=e.J_WORKFLOW):
    due = dt.datetime.combine(DAY, e.WORKFLOWS[w][2], tzinfo=e.UTC)
    return dict(id=123, workflow_id=e.WORKFLOWS[w][0], event='workflow_dispatch', run_attempt=1, head_branch='main', head_sha='a'*40, display_title=e.run_title(w, DAY), actor={'login':e.ACTOR}, triggering_actor={'login':e.ACTOR}, repository={'full_name':e.REPOSITORY}, head_repository={'full_name':e.REPOSITORY}, created_at=due.isoformat(), status='completed', conclusion='success')

def env_for(w=e.J_WORKFLOW):
    return {e.SECRET:KEY,e.ENABLED:'true',e.START:DAY.isoformat(),e.EXECUTION_INPUT:e.execution_id(w,DAY),e.RECEIPT_INPUT:e.make_receipt(KEY,w,DAY),'GITHUB_REPOSITORY':e.REPOSITORY,'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_RUN_ATTEMPT':'1','GITHUB_RUN_ID':'123','GITHUB_SHA':'a'*40}

def api_for(run, rows=None, count=None):
    rows = [run] if rows is None else rows
    return lambda path: run if path.startswith('runs/') else {'workflow_runs':rows,'total_count':len(rows) if count is None else count}

@pytest.mark.parametrize('w',[e.J_WORKFLOW,e.K_WORKFLOW])
def test_claim(w):
    run=run_for(w); env=env_for(w)
    claim=e.claim_external(w,env,api_for(run))
    assert e.claim_matches(w,DAY,claim,run,env)
    assert KEY not in str(claim)

@pytest.mark.parametrize('field,value',[(e.ENABLED,'false'),(e.RECEIPT_INPUT,'0'*64),(e.EXECUTION_INPUT,'bad'),(e.START,'2026-12-15'),('GITHUB_RUN_ATTEMPT','2'),('GITHUB_SHA','b'*40),('GITHUB_REPOSITORY','other/repo')])
def test_invalid_authorization(field,value):
    env=env_for(); env[field]=value
    with pytest.raises(ValueError): e.claim_external(e.J_WORKFLOW,env,api_for(run_for()))

@pytest.mark.parametrize('field,value',[('event','schedule'),('head_branch','dev'),('run_attempt',2),('actor',{'login':'other'}),('created_at','2026-12-14T09:00:00Z'),('workflow_id',5),('display_title','Manual regression')])
def test_invalid_metadata(field,value):
    run=run_for(); run[field]=value
    assert not e.valid_run(e.J_WORKFLOW,DAY,run)
    with pytest.raises(ValueError): e.claim_external(e.J_WORKFLOW,env_for(),api_for(run))

@pytest.mark.parametrize('mode',['duplicate','native','incomplete','missing'])
def test_history_fails_closed(mode):
    run=run_for(); rows=[run]; count=None
    if mode=='duplicate': rows.append(dict(run,id=456))
    if mode=='native': rows.append(dict(run,id=456,event='schedule',display_title='native'))
    if mode=='incomplete': count=2
    if mode=='missing': rows=[]
    with pytest.raises(ValueError): e.claim_external(e.J_WORKFLOW,env_for(),api_for(run,rows,count))

def test_receipt_scope():
    receipt=e.make_receipt(KEY,e.J_WORKFLOW,DAY)
    assert not e.verify_receipt(KEY,e.K_WORKFLOW,DAY,receipt)
    assert not e.verify_receipt(KEY,e.J_WORKFLOW,DAY+dt.timedelta(days=1),receipt)
    assert not e.verify_receipt('cd'*32,e.J_WORKFLOW,DAY,receipt)

@pytest.mark.parametrize('status,conclusion,expected',[('queued',None,'IN_PROGRESS'),('completed','failure','FAILED_OR_UNCERTAIN'),('completed','success','EVIDENCE_REQUIRED')])
def test_classify(status,conclusion,expected):
    assert e.classify_external(DAY,[dict(run_for(),status=status,conclusion=conclusion)])[0]==expected
