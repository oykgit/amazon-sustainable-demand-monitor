"""Isolated notification outbox rehearsal. No live email transport or Neon connection."""
import argparse
import hashlib
import json
import re
import sqlite3
import uuid
from pathlib import Path
from phase44d_reporting import build_reports

SCHEMA = '''CREATE TABLE IF NOT EXISTS phase50g_simulated_outbox (
 notification_id TEXT PRIMARY KEY, payload TEXT NOT NULL,
 payload_hash TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
 ('READY','CLAIMED','MOCK_ACCEPTED','REVIEW_REQUIRED','MOCK_DELIVERED')),
 claim_token TEXT, provider_id TEXT UNIQUE,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
)'''
TABLE = 'phase50g_simulated_outbox'
KINDS = {'DAILY_SUMMARY','WEEKLY_SUMMARY','OPPORTUNITY_REVIEW','EVIDENCE_GAP','REJECTION_NOTICE','SYSTEM_WARNING'}

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=False)

def validate(n):
    if n.get('delivery_status') != 'PREVIEW_ONLY' or n.get('kind') not in KINDS or not isinstance(n.get('subject'),str) or not n['subject'].startswith('[SIMULATED / NOT SENT]') or '\n' in n['subject'] or '\r' in n['subject']:
        raise ValueError('Only simulated previews are accepted')
    identity = {k:n[k] for k in ('kind','key','period')}
    identity['mode']='SYNTHETIC_OFFLINE_ONLY'
    if n['period'] is None: identity['payload']=n['payload']
    # Match the existing Phase 4.4D identity algorithm exactly.
    expected=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',', ':'),allow_nan=False).encode()).hexdigest()
    if n.get('notification_id')!=expected: raise ValueError('Invalid notification identity')
    raw=canonical(n)
    if len(raw.encode())>262144: raise ValueError('Oversized notification')
    return raw, hashlib.sha256(raw.encode()).hexdigest()

class Ledger:
    def __init__(self, connection, postgres=False):
        self.conn=connection; self.marker='%s' if postgres else '?'
    def execute(self, sql, args=(), fetch=False):
        cur=self.conn.cursor()
        try:
            cur.execute(sql.replace('?',self.marker),args)
            result=cur.fetchall() if fetch else cur.rowcount
            self.conn.commit(); return result
        except BaseException:
            self.conn.rollback(); raise
        finally: cur.close()
    def init(self): self.execute(SCHEMA)
    def enqueue(self,n):
        raw,digest=validate(n); key=n['notification_id']
        inserted=self.execute(f'INSERT INTO {TABLE}(notification_id,payload,payload_hash,state) VALUES (?,?,?,\'READY\') ON CONFLICT(notification_id) DO NOTHING RETURNING notification_id',(key,raw,digest),True)
        if inserted:return 'INSERTED'
        old=self.execute(f'SELECT payload_hash FROM {TABLE} WHERE notification_id=?',(key,),True)[0][0]
        # Periodic reports keep their original snapshot; changed content is explicitly reported.
        return 'DUPLICATE' if old==digest else 'IDENTITY_CONTENT_CONFLICT'
    def claim(self,key):
        token=uuid.uuid4().hex
        rows=self.execute(f"UPDATE {TABLE} SET state='CLAIMED',claim_token=?,updated_at=CURRENT_TIMESTAMP WHERE notification_id=? AND state='READY' RETURNING payload",(token,key),True)
        return (token,json.loads(rows[0][0])) if rows else None
    def finish(self,key,token,provider_id=None):
        if provider_id is not None and (not isinstance(provider_id,str) or provider_id != 'mock-'+key or not re.fullmatch(r'mock-[a-f0-9]{64}',provider_id)):
            raise ValueError('Only mock provider identities accepted')
        state='MOCK_ACCEPTED' if provider_id else 'REVIEW_REQUIRED'
        return self.execute(f"UPDATE {TABLE} SET state=?,provider_id=?,updated_at=CURRENT_TIMESTAMP WHERE notification_id=? AND claim_token=? AND state='CLAIMED'",(state,provider_id,key,token))==1
    def reconcile_mock_delivery(self,key,provider_id):
        if provider_id!='mock-'+key: raise ValueError('Mismatched mock evidence')
        return self.execute(f"UPDATE {TABLE} SET state='MOCK_DELIVERED',updated_at=CURRENT_TIMESTAMP WHERE notification_id=? AND provider_id=? AND state='MOCK_ACCEPTED'",(key,provider_id))==1
    def states(self):
        return dict(self.execute(f'SELECT notification_id,state FROM {TABLE} ORDER BY notification_id',fetch=True))

def brevo_preview(n):
    validate(n)
    return {'sender':{'email':'sender@example.invalid','name':'Amazon Monitor simulation'},'to':[{'email':'recipient@example.invalid'}],'subject':n['subject'],'textContent':'SIMULATED / NOT SENT\n'+canonical(n['payload'])}

def mock_send(ledger,key,transport):
    claimed=ledger.claim(key)
    if not claimed:return 'NOT_CLAIMED'
    token,n=claimed
    try:
        result=transport(brevo_preview(n),key)
        if result!='mock-'+key: raise ValueError('Unconfirmed mock response')
    except Exception:
        ledger.finish(key,token); return 'REVIEW_REQUIRED'
    if not ledger.finish(key,token,result): raise RuntimeError('Claim lost; review required')
    return 'MOCK_ACCEPTED'

def notifications(root):
    paths=['fixtures/phase44b/products.json','fixtures/phase44a/phase43h-operations-report.json','fixtures/phase44c/strategies.json','fixtures/phase44d/health.json']
    report,_=build_reports(*(json.loads((root/p).read_text()) for p in paths))
    return report['notifications']

def rehearsal(root, db):
    ns=notifications(root)
    with sqlite3.connect(db) as c:
        l=Ledger(c); l.init(); first=[l.enqueue(n) for n in ns]
    with sqlite3.connect(db) as c:
        l=Ledger(c); replay=[l.enqueue(n) for n in ns]
        key=ns[0]['notification_id']; key2=ns[1]['notification_id']; key3=ns[2]['notification_id']
        accepted=mock_send(l,key,lambda p,k:'mock-'+k)
        delivered=l.reconcile_mock_delivery(key,'mock-'+key)
        def timeout(p,k): raise TimeoutError('simulated ambiguous response')
        uncertain=mock_send(l,key2,timeout)
        l.claim(key3) # Simulate crash after durable claim; no automatic reclaim.
    with sqlite3.connect(db) as c:
        l=Ledger(c); blocked=[mock_send(l,k,lambda p,k:'mock-'+k) for k in (key,key2,key3)]; states=l.states()
    if first.count('INSERTED')!=len(ns) or replay.count('DUPLICATE')!=len(ns) or accepted!='MOCK_ACCEPTED' or not delivered or uncertain!='REVIEW_REQUIRED' or blocked!=['NOT_CLAIMED']*3: raise RuntimeError('Rehearsal failed')
    return {'phase':'5.0G','status':'OFFLINE_NOTIFICATION_LEDGER_READY','mode':'SYNTHETIC_OFFLINE_ONLY','notifications_enqueued':len(ns),'duplicates_suppressed':len(ns),'mock_acceptances':1,'mock_deliveries':1,'uncertain_outcomes':1,'interrupted_claims':1,'replay_claims_blocked':len(blocked),'states':states,'storage_backend':'SQLite rehearsal file','neon_connected':False,'brevo_connected':False,'emails_sent':0,'actual_deliveries':0,'network_requests':0,'paid_calls':0,'purchases_enabled':False,'commercial_reporting_enabled':False,'live_authorized':False,'production_ready':False,'remaining_gates':['POSTGRES_HOSTED_VALIDATION','NEON_SCHEMA_AND_ROLE_AUTHORIZATION','BREVO_LIVE_TRANSPORT_AND_DELIVERY_RECONCILIATION','REAL_REPORT_SOURCE','SCHEDULER_COMMISSIONING','RENDER_INTEGRATION']}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--output-dir',type=Path,required=True); a=p.parse_args(); a.output_dir.mkdir(parents=True,exist_ok=True)
    db=a.output_dir/'phase50g-rehearsal.sqlite'; report=rehearsal(Path(__file__).resolve().parent,db)
    (a.output_dir/'phase50g-notification-report.json').write_text(json.dumps(report,indent=2)+'\n'); print(report['status'])
if __name__=='__main__':main()
