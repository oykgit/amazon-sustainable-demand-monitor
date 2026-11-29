"""Offline persistent queue rehearsal. No production connector or provider transport."""
import hashlib
import json
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from phase40a_orchestration import SAFETY
from phase40e_enrichment import report as enrichment_report

INTERVALS = {'HIGH': 1, 'MEDIUM': 3, 'LOW': 7, 'REVIEW': 7, 'REJECTED': 30}
RANK = {'HIGH': 0, 'MEDIUM': 1, 'REVIEW': 2, 'LOW': 3, 'REJECTED': 4}
UTC = timezone.utc
DDL = '''CREATE TABLE IF NOT EXISTS queue (
 id TEXT PRIMARY KEY, market TEXT NOT NULL, engine TEXT NOT NULL,
 subject TEXT NOT NULL, source TEXT NOT NULL, priority TEXT NOT NULL,
 due TEXT NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
 lease_until TEXT, lease_token TEXT, last_result TEXT, updated TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS clock (id INTEGER PRIMARY KEY CHECK(id=1), last_at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, units INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, task TEXT NOT NULL,
 at TEXT NOT NULL, event TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS queue_due ON queue(state,due,priority);'''


def stamp(now):
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() != timedelta(0) or now.microsecond:
        raise ValueError('UTC_SECONDS_REQUIRED')
    return now.astimezone(UTC).isoformat()


def bounded_int(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError('INVALID_LIMIT')
    return value


def identity(row):
    market, engine = row['market'], row['engine']
    if market not in ('IE','UK') or engine not in ('RESELLING','FBA_LAUNCH'):
        raise ValueError('INVALID_SCOPE')
    subject = row['asin'] if engine == 'RESELLING' else row['design_id']
    pattern = r'[A-Z0-9]{10}' if engine == 'RESELLING' else r'[a-f0-9]{64}'
    source = row['source_ref']
    if not isinstance(subject,str) or not re.fullmatch(pattern,subject) or not isinstance(source,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}',source):
        raise ValueError('INVALID_IDENTITY')
    key=hashlib.sha256(json.dumps([market,engine,subject,source],separators=(',',':')).encode()).hexdigest()
    return key,market,engine,subject,source


class Queue:
    """Caller-owned SQLite file inside a disposable workspace. No Neon connection."""
    def __init__(self, path):
        self.conn=sqlite3.connect(path,timeout=10,isolation_level=None)
        self.conn.row_factory=sqlite3.Row
        self.conn.executescript(DDL)

    def close(self): self.conn.close()

    @contextmanager
    def transaction(self):
        self.conn.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def advance_clock(self, at):
        row=self.conn.execute("SELECT last_at FROM clock WHERE id=1").fetchone()
        if row and row[0]>at: raise ValueError("CLOCK_REGRESSION")
        self.conn.execute("INSERT INTO clock VALUES (1,?) ON CONFLICT(id) DO UPDATE SET last_at=excluded.last_at",(at,))

    def event(self,key,at,event):
        self.conn.execute('INSERT INTO events(task,at,event) VALUES (?,?,?)',(key,at,event))

    def ingest(self, rows, now):
        at=stamp(now)
        if not isinstance(rows,list) or len(rows)>1000: raise ValueError('INVALID_BATCH')
        added=0
        with self.transaction():
            self.advance_clock(at)
            for row in rows:
                key,market,engine,subject,source=identity(row)
                status=row['status']
                if status not in ('REJECTED','REVIEW_REQUIRED'): raise ValueError('UNSUPPORTED_ENRICHMENT_STATUS')
                if any(row.get(k)!=v or type(row.get(k)) is not type(v) for k,v in SAFETY.items()): raise ValueError('UNSAFE_EVIDENCE')
                priority='REJECTED' if status=='REJECTED' else 'REVIEW'
                # New reports never silently overwrite existing queue state or leases.
                cur=self.conn.execute('INSERT OR IGNORE INTO queue(id,market,engine,subject,source,priority,due,state,last_result,updated) VALUES (?,?,?,?,?,?,?,?,?,?)',(key,market,engine,subject,source,priority,stamp(now+timedelta(days=INTERVALS[priority])),'WAITING',status,at))
                if cur.rowcount:
                    added+=1; self.event(key,at,'INGESTED')
        return {'inserted':added,'duplicates':len(rows)-added}

    def claim(self, now, limit=10, daily_cap=20, lease_minutes=15):
        at=stamp(now); day=now.date().isoformat()
        bounded_int(limit,1,100); bounded_int(daily_cap,0,1000); bounded_int(lease_minutes,1,60)
        out=[]
        with self.transaction():
            self.advance_clock(at)
            # Expired work can be retried, but consumed allowance is never refunded.
            expired=self.conn.execute("SELECT id,attempts FROM queue WHERE state='LEASED' AND lease_until<=?",(at,)).fetchall()
            for row in expired:
                state='PAUSED' if row['attempts']>=3 else 'WAITING'
                self.conn.execute('UPDATE queue SET state=?,lease_until=NULL,lease_token=NULL,updated=? WHERE id=?',(state,at,row['id']))
                self.event(row['id'],at,'LEASE_EXPIRED')
            used=self.conn.execute('SELECT units FROM usage WHERE day=?',(day,)).fetchone()
            room=max(0,daily_cap-(used[0] if used else 0))
            rows=self.conn.execute("SELECT * FROM queue WHERE state='WAITING' AND due<=? ORDER BY due, id",(at,)).fetchall()
            # Overdue tasks receive precedence, then priority, then stable ID.
            rows=sorted(rows,key=lambda r:(r['due'],RANK[r['priority']],r['id']))[:min(limit,room)]
            for row in rows:
                token=hashlib.sha256(f"{row['id']}:{at}:{row['attempts']+1}".encode()).hexdigest()
                self.conn.execute("UPDATE queue SET state='LEASED',attempts=attempts+1,lease_until=?,lease_token=?,updated=? WHERE id=?",(stamp(now+timedelta(minutes=lease_minutes)),token,at,row['id']))
                self.event(row['id'],at,'CLAIMED'); out.append({'id':row['id'],'token':token,'market':row['market'],'engine':row['engine']})
            if out:self.conn.execute('INSERT INTO usage VALUES (?,?) ON CONFLICT(day) DO UPDATE SET units=units+excluded.units',(day,len(out)))
        return out

    def finish(self, task, now, result):
        at=stamp(now)
        if result not in ('REJECTED','REVIEW_REQUIRED','TEMPORARY_FAILURE','PERMANENT_CONFLICT'): raise ValueError('INVALID_RESULT')
        with self.transaction():
            self.advance_clock(at)
            row=self.conn.execute('SELECT * FROM queue WHERE id=?',(task['id'],)).fetchone()
            if not row or row['state']!='LEASED' or row['lease_token']!=task['token'] or row['lease_until']<=at or row['updated']>at: raise ValueError('STALE_OR_INVALID_LEASE')
            if result=='TEMPORARY_FAILURE':
                state='PAUSED' if row['attempts']>=3 else 'WAITING'; due=now+timedelta(minutes=15*2**(row['attempts']-1)); priority=row['priority']; attempts=row['attempts']
            elif result=='PERMANENT_CONFLICT':
                state='PAUSED'; due=now; priority='REJECTED'; attempts=0
            else:
                state='WAITING'; priority='REJECTED' if result=='REJECTED' else 'REVIEW'; due=now+timedelta(days=INTERVALS[priority]); attempts=0
            self.conn.execute('UPDATE queue SET state=?,priority=?,due=?,attempts=?,last_result=?,lease_token=NULL,lease_until=NULL,updated=? WHERE id=?',(state,priority,stamp(due),attempts,result,at,row['id']))
            self.event(row['id'],at,result)

    def snapshot(self):
        return [dict(r) for r in self.conn.execute('SELECT id,market,engine,subject,source,priority,due,state,attempts,last_result FROM queue ORDER BY id')]


def demonstration():
    now=datetime(2026,11,29,tzinfo=UTC)
    rows=enrichment_report()['assessments']
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'synthetic.sqlite'; q=Queue(path)
        first=q.ingest(rows,now); early=q.claim(now); q.close()
        q=Queue(path); repeat=q.ingest(rows,now+timedelta(days=1)); due=now+timedelta(days=30)
        batch=q.claim(due,limit=10,daily_cap=5)
        for i,task in enumerate(batch):q.finish(task,due,'TEMPORARY_FAILURE' if i==0 else 'REJECTED')
        capped=q.claim(due,daily_cap=5); q.close()
        q=Queue(path); nextday=q.claim(due+timedelta(days=1),daily_cap=5)
        for task in nextday:q.finish(task,due+timedelta(days=1),'REJECTED')
        snapshot=q.snapshot(); events=q.conn.execute('SELECT count(*) FROM events').fetchone()[0]; usage=[dict(r) for r in q.conn.execute('SELECT * FROM usage ORDER BY day')]; q.close()
    return dict(phase='4.0F',mode='SYNTHETIC_DISPOSABLE_SQLITE',initial=first,repeat=repeat,early_claims=len(early),first_due_claims=len(batch),same_day_extra_claims=len(capped),next_day_claims=len(nextday),queue=snapshot,events=events,simulated_usage=usage,phase40e_completion_required=True,neon_writes=0,local_sqlite_persistence_tested=True,provider_refresh_executed=False,**SAFETY)

if __name__=='__main__':print(json.dumps(demonstration(),indent=2))
