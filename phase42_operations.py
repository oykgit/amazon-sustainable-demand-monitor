"""Synthetic operational snapshot and deduplicated report ledger. No delivery or provider calls."""
import json, tempfile
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from phase41_recommendations import report, safe, digest, key
from phase40f_scheduler import Queue, identity, stamp, INTERVALS
from phase40a_orchestration import SAFETY

DDL = '''CREATE TABLE IF NOT EXISTS phase42_runs(day TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS phase42_outbox(id TEXT PRIMARY KEY, kind TEXT NOT NULL, period TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL CHECK(state='PREVIEW_ONLY'));'''

def validate(r):
    safe(r)
    if r['phase']!='4.1' or r['mode']!='SYNTHETIC_OFFLINE_ONLY': raise ValueError('INVALID_MODE')
    seen=set()
    for row in r['rows']:
        safe(row); k=key(row['identity'])
        if k in seen or row['decision'] not in ('Rejected','Review') or type(row['purchase_quantity']) is not int or row['purchase_quantity']!=0 or row['provenance']['authenticated'] is not False: raise ValueError('UNSAFE_ROW')
        seen.add(k)
        if len(row['methods'])!=2 or {m['method'] for m in row['methods']}!={'FBA','FBM'} or any(m['decision'] not in ('Rejected','Review') for m in row['methods']): raise ValueError('UNSAFE_METHOD')
        if row['decision']!=('Rejected' if all(m['decision']=='Rejected' for m in row['methods']) else 'Review'): raise ValueError('DECISION_MISMATCH')
    if r['counts']!=dict(Counter(x['decision'] for x in r['rows'])): raise ValueError('COUNTS_MISMATCH')
    a=r['actual_allocation']; safe(a)
    if a['selected'] or float(a['reserved_peak_eur'])!=0: raise ValueError('UNSAFE_ALLOCATION')
    return r

def queue_rows(r):
    return [dict(market=i['market'],engine=i['engine'],asin=i['reference_asin'],design_id=i['design_id'],source_ref=i['source_ref'],status='REJECTED' if x['decision']=='Rejected' else 'REVIEW_REQUIRED',**SAFETY) for x in r['rows'] for i in [x['identity']]]

def messages(r,now):
    day=now.date().isoformat(); y,w,_=now.isocalendar(); week=f'{y}-W{w:02d}'
    body=f'SYNTHETIC OFFLINE PREVIEW — not investment advice or live market evidence.\nAs of {day} UTC\nRecords: {len(r["rows"])}; decisions: {r["counts"]}\nVerified opportunities: 0; actual allocation: EUR 0.\nRemaining gates: '+', '.join(r['remaining_gates'])
    # Weekly digest explicitly describes a snapshot, not historical weekly performance.
    return [('daily',day,'Offline daily research preview',body),('weekly',week,'Offline weekly snapshot preview',body),('system',digest(r['remaining_gates']),'Offline readiness gates', 'SYNTHETIC PREVIEW: '+', '.join(r['remaining_gates']))]

class Operations:
    def __init__(self, path):
        self.q=Queue(path); self.q.conn.executescript(DDL)
    def close(self): self.q.close()
    def persist(self,r,now):
        validate(r); at=stamp(now); day=now.date().isoformat(); fingerprint=digest(r)
        # Serialize ingestion and report publication in the same transaction.
        with self.q.transaction():
            previous=self.q.conn.execute('SELECT fingerprint FROM phase42_runs WHERE day=?',(day,)).fetchone()
            if previous and previous[0]!=fingerprint: raise ValueError('DAILY_SNAPSHOT_CONFLICT')
            self.q.advance_clock(at)
            rows=queue_rows(r); inserted=0
            for row in rows:
                k,market,engine,subject,source=identity(row)
                priority='REJECTED' if row['status']=='REJECTED' else 'REVIEW'
                cur=self.q.conn.execute('INSERT OR IGNORE INTO queue(id,market,engine,subject,source,priority,due,state,last_result,updated) VALUES (?,?,?,?,?,?,?,?,?,?)',(k,market,engine,subject,source,priority,stamp(now+timedelta(days=INTERVALS[priority])),'WAITING',row['status'],at))
                if cur.rowcount:
                    inserted+=1;self.q.event(k,at,'INGESTED')
            result=dict(inserted=inserted,duplicates=len(rows)-inserted)
            self.q.conn.execute('INSERT INTO phase42_runs VALUES (?,?,?) ON CONFLICT(day) DO NOTHING',(day,fingerprint,json.dumps(r,sort_keys=True,allow_nan=False)))
            added=0
            for kind,period,subject,body in messages(r,now):
                c=self.q.conn.execute('INSERT INTO phase42_outbox VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING',(digest([kind,period]),kind,period,subject,body,'PREVIEW_ONLY')); added+=c.rowcount
        return dict(queue=result,report_previews_added=added)
    def latest(self):
        row=self.q.conn.execute('SELECT day,fingerprint,payload FROM phase42_runs ORDER BY day DESC LIMIT 1').fetchone()
        if not row:return None
        payload=json.loads(row[2]); validate(payload)
        if digest(payload)!=row[1]:raise ValueError('SNAPSHOT_INTEGRITY')
        return dict(day=row[0],recommendations=payload,queue=self.q.snapshot(),outbox=[dict(x) for x in self.q.conn.execute('SELECT kind,period,state FROM phase42_outbox ORDER BY kind,period')])

def demonstration():
    r=report(); now=datetime(2026,11,30,tzinfo=timezone.utc)
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'preview.db'; o=Operations(p)
        try:first=o.persist(r,now)
        finally:o.close()
        o=Operations(p)
        try:
            repeat=o.persist(r,now); nextday=o.persist(r,now+timedelta(days=1)); latest=o.latest()
        finally:o.close()
    return dict(phase='4.2',mode='DISPOSABLE_SQLITE_PREVIEW',first=first,repeat=repeat,nextday=nextday,latest=latest,emails_sent=0,provider_refresh_executed=False,**SAFETY)

def render_preview(st):
    st.caption('Offline synthetic snapshot; no Neon writes or email delivery. Recomputed locally, not the scheduled artifact.')
    d=demonstration()['latest']; r=d['recommendations']
    st.metric('Research records',len(r['rows'])); st.metric('Verified opportunities',0)
    st.dataframe([dict(market=x['identity']['market'],engine=x['identity']['engine'],asin=x['identity']['reference_asin'],source=x['identity']['source_ref'],decision=x['decision'],FBA=next(m['contribution'] for m in x['methods'] if m['method']=='FBA'),FBM=next(m['contribution'] for m in x['methods'] if m['method']=='FBM')) for x in r['rows']],use_container_width=True)
    st.dataframe(d['queue'],use_container_width=True); st.dataframe(d['outbox'],use_container_width=True)
    st.write('Outstanding:',r['remaining_gates'])

if __name__=='__main__':print(json.dumps(demonstration(),indent=2,allow_nan=False))
