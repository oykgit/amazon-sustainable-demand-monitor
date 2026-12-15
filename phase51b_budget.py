"""Offline persistent budget contract. No transport or production authorization."""
import argparse
import datetime as dt
import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path
from phase51b_keepa import selection, DOMAIN, normalize

# Proposed commissioning limits, not provider pricing or spending authorization.
MAX_CALLS = 2
MAX_TOKENS = 24
RESERVE = 12
CACHE_SECONDS = 86400

class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=15, isolation_level=None)
        self.db.execute('''CREATE TABLE IF NOT EXISTS keepa_requests (
            id TEXT PRIMARY KEY, day TEXT NOT NULL, fingerprint TEXT NOT NULL,
            created INTEGER NOT NULL, reserved INTEGER NOT NULL,
            actual INTEGER, state TEXT NOT NULL, payload TEXT,
            UNIQUE(day,fingerprint))''')
    def close(self):
        self.db.close()
    def claim(self, now):
        if now.tzinfo is None: raise ValueError('UTC timestamp required')
        now = now.astimezone(dt.timezone.utc)
        day = now.date().isoformat(); stamp = int(now.timestamp())
        fingerprint = hashlib.sha256(json.dumps({'domain':DOMAIN,'selection':selection()},sort_keys=True,separators=(',',':')).encode()).hexdigest()
        eid = day + ':' + fingerprint
        self.db.execute('BEGIN IMMEDIATE')
        try:
            if self.db.execute("SELECT 1 FROM keepa_requests WHERE state IN ('CLAIMED','UNCERTAIN','OVERRUN') LIMIT 1").fetchone():
                return {'status':'REVIEW_REQUIRED'}
            cached = self.db.execute("SELECT payload FROM keepa_requests WHERE fingerprint=? AND state='COMPLETE' AND created<=? AND created>? ORDER BY created DESC LIMIT 1",(fingerprint,stamp,stamp-CACHE_SECONDS)).fetchone()
            if cached: return {'status':'CACHE_HIT','payload':json.loads(cached[0])}
            if self.db.execute('SELECT 1 FROM keepa_requests WHERE id=?',(eid,)).fetchone(): return {'status':'DUPLICATE_BLOCKED'}
            count,used = self.db.execute('SELECT COUNT(*),COALESCE(SUM(MAX(reserved,COALESCE(actual,0))),0) FROM keepa_requests WHERE day=?',(day,)).fetchone()
            if count>=MAX_CALLS or used+RESERVE>MAX_TOKENS: return {'status':'BUDGET_BLOCKED'}
            self.db.execute('INSERT INTO keepa_requests VALUES (?,?,?,?,?,NULL,?,NULL)',(eid,day,fingerprint,stamp,RESERVE,'CLAIMED'))
            return {'status':'RESERVED','id':eid}
        finally:
            self.db.commit() if not __import__('sys').exc_info()[0] else self.db.rollback()
    def settle(self,eid,raw):
        # Never retry malformed or ambiguous provider responses.
        try:
            result=normalize(raw); actual=result['simulated_tokens_consumed']
            if actual is None: raise ValueError('unknown cost')
            state='OVERRUN' if actual>RESERVE else 'COMPLETE'
        except (ValueError,TypeError,UnicodeError,KeyError):
            result=None; actual=None; state='UNCERTAIN'
        changed=self.db.execute("UPDATE keepa_requests SET state=?,actual=?,payload=? WHERE id=? AND state='CLAIMED'",(state,actual,json.dumps(result) if state=='COMPLETE' else None,eid)).rowcount
        return state if changed==1 else 'SETTLEMENT_BLOCKED'
    def usage(self):
        return [{'day':r[0],'requests':r[1],'reserved_tokens':r[2],'reported_tokens_known':r[3],'unknown_cost_requests':r[4],'charged_budget_tokens':r[5]} for r in self.db.execute('SELECT day,COUNT(*),SUM(reserved),SUM(actual),SUM(actual IS NULL),SUM(MAX(reserved,COALESCE(actual,0))) FROM keepa_requests GROUP BY day ORDER BY day')]

def demo():
    with tempfile.TemporaryDirectory() as d:
        l=Ledger(Path(d)/'offline.sqlite'); now=dt.datetime(2026,12,15,8,tzinfo=dt.timezone.utc)
        claim=l.claim(now); settled=l.settle(claim['id'],Path('fixtures/phase51b/finder.json').read_bytes()); replay=l.claim(now); usage=l.usage(); l.close()
        return {'phase':'5.1B.2','status':'OFFLINE_BUDGET_CONTRACT_READY','mode':'SIMULATED','claim':claim['status'],'settlement':settled,'replay':replay['status'],'usage':usage,'limits':{'daily_requests':MAX_CALLS,'daily_reserved_tokens':MAX_TOKENS,'reservation_per_finder':RESERVE},'actual_network_requests':0,'actual_tokens_consumed':0,'live_enabled':False,'production_ready':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--output',type=Path,required=True); a=p.parse_args(); r=demo(); a.output.write_text(json.dumps(r,indent=2)+'\n'); print(r['status'])
