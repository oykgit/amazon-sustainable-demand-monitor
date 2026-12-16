"""Offline acceptance gate; never authorizes commercial activation."""
import argparse, hashlib, json, re, sqlite3
from pathlib import Path
from contextlib import closing

GROUPS = {'phase51ball':38,'research_plan51':18,'keepa_transport51':15,'campaign51':15,'phase51call':54,'phase51d_storage':19,'phase50d_finance':20,'phase50e_supplier':20,'phase51e_commercial':19,'phase51f_reporting':15,'phase51g_operation':12}
BLOCKERS = ['Live Keepa transport and category verification','Provider licensing and retention/deletion enforcement','Genuine evidence ingestion and product classification','Actual demand and competition evidence','Supplier discovery, quotations and compliance','Monthly cash flow and replenishment affordability','Persistent production notification ledger and Brevo delivery','Live Render dashboard integration and access verification','Phase 4.3K permanent scheduler acceptance','Customer intelligence and innovation phases 5.2–5.13','Explicit owner authorization and subscription budget']
def require(condition, label):
    if not condition: raise ValueError(label)

def check_log(text, count):
    require(re.findall(r'^Ran (\d+) tests? in .*$',text,re.M)==[str(count)],'TEST_COUNT_MISMATCH')
    require(len(re.findall(r'^test_.* \.\.\. ok$',text,re.M))==count,'TEST_RESULTS_INCOMPLETE')
    require(len(re.findall(r'^OK$',text,re.M))==1 and not re.search(r'(?m)^(FAILED|Traceback|ERROR:|FAIL:|Error:)',text),'TEST_RUN_FAILED')

def check_report(data):
    first,replay=data['first'],data['replay']
    for r in (first,replay):
        require(r['status']=='OFFLINE_OPERATION_READY','OPERATION_NOT_READY')
        require(all(type(r[k]) is int and r[k]==0 for k in ('provider_requests','emails_sent','production_writes','unresolved_notifications')),'SIDE_EFFECT_OR_UNRESOLVED')
        require(all(r[k] is False for k in ('live_enabled','production_ready','purchases_enabled')),'UNSAFE_AUTHORIZATION')
        require(r['unique_candidates']==3 and r['history_assessments']==1 and r['finance_records']==2,'FIXTURE_COUNTS_CHANGED')
        require(sorted(r['missing_asins'])==['TEST000002','TEST000003'],'MISSING_EVIDENCE_CHANGED')
        candidates=r['report']['summary']['candidates']
        require(len(candidates)==2 and {c['budget_eur'] for c in candidates}=={500,1000},'BUDGET_SCENARIOS_CHANGED')
        for c in candidates:
            require(c['commercial_eligible'] is False and c['customer_intelligence']['status']=='NOT_IMPLEMENTED' and c['customer_intelligence']['reviews_analysed'] is None,'EVIDENCE_PROMOTION')
            require(all(o['annual'] is None or o['annual']['actual_profit_eur'] is None for o in c['options']),'FABRICATED_PROFIT')
    require(first['inserted']==7 and replay['inserted']==0 and replay['already_stored']==7,'EVIDENCE_REPLAY_FAILED')
    require(first['outbox']=={'INSERTED':10,'DUPLICATE':0,'IDENTITY_CONTENT_CONFLICT':0} and replay['outbox']=={'INSERTED':0,'DUPLICATE':10,'IDENTITY_CONTENT_CONFLICT':0},'OUTBOX_REPLAY_FAILED')
    require(first['discovery']['simulated_tokens']==11 and first['history']['simulated_tokens']==1 and replay['discovery']['status']=='DUPLICATE_BLOCKED' and replay['history']['status']=='BUDGET_BLOCKED','BUDGET_REPLAY_FAILED')

def audit(folder):
    folder=Path(folder)
    for name,count in GROUPS.items(): check_log((folder/(name+'-tests.log')).read_text(),count)
    check_report(json.loads((folder/'phase51g-report.json').read_text()))
    with closing(sqlite3.connect((folder/'outbox.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as conn:
        require(conn.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'SQLITE_CORRUPT')
        require(conn.execute('SELECT state,count(*) FROM phase50g_simulated_outbox GROUP BY state').fetchall()==[('READY',10)],'OUTBOX_STATE_MISMATCH')
    require((folder/'phase51g-preview.html').stat().st_size>0,'PREVIEW_MISSING')
    return {'status':'CORE_OFFLINE_ACCEPTANCE_PASSED','regression_tests':sum(GROUPS.values()),'production_ready':False,'live_enabled':False,'purchases_enabled':False,'provider_requests':0,'emails_sent':0,'production_writes':0,'activation_blockers':BLOCKERS,'evidence_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir()) if p.is_file() and p.name!='phase51h-report.json'}}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--evidence-dir',type=Path,required=True); a=p.parse_args()
    result=audit(a.evidence_dir); (a.evidence_dir/'phase51h-report.json').write_text(json.dumps(result,indent=2)+'\n'); print(result['status'])
