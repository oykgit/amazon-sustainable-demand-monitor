"""Keepa transport commissioning. No live CLI; production dispatch not authorized."""
import datetime as dt
import hashlib
import json
import ssl
import urllib.request
import urllib.parse
from phase51b_keepa import selection, normalize, DOMAIN, MAX_BYTES
from phase51b_budget import MAX_CALLS, MAX_TOKENS, RESERVE, CACHE_SECONDS

DDL = '''CREATE TABLE IF NOT EXISTS keepa_commissioning_requests (
 id text PRIMARY KEY, day date NOT NULL, fingerprint text NOT NULL,
 created bigint NOT NULL, reserved integer NOT NULL CHECK(reserved > 0),
 actual integer CHECK(actual >= 0), state text NOT NULL CHECK(state IN
 ('CLAIMED','COMPLETE','UNCERTAIN','OVERRUN','BALANCE_BLOCKED')),
 payload text, UNIQUE(day,fingerprint))'''
FINGERPRINT = hashlib.sha256(json.dumps({'domain':DOMAIN,'selection':selection()},sort_keys=True,separators=(',',':')).encode()).hexdigest()

class PgLedger:
    """Use a dedicated shared database/role. No automatic schema creation."""
    def __init__(self, conn):
        if conn.autocommit: raise ValueError('transaction required')
        self.conn = conn
    def claim(self, now):
        if now.tzinfo is None: raise ValueError('timezone required')
        now=now.astimezone(dt.timezone.utc); day=now.date(); stamp=int(now.timestamp()); eid=f'{day}:{FINGERPRINT}'
        with self.conn, self.conn.cursor() as c:
            c.execute('LOCK TABLE keepa_commissioning_requests IN EXCLUSIVE MODE')
            c.execute("SELECT 1 FROM keepa_commissioning_requests WHERE state IN ('CLAIMED','UNCERTAIN','OVERRUN') LIMIT 1")
            if c.fetchone(): return {'status':'REVIEW_REQUIRED'}
            c.execute("SELECT payload FROM keepa_commissioning_requests WHERE fingerprint=%s AND state='COMPLETE' AND created<=%s AND created>%s ORDER BY created DESC LIMIT 1",(FINGERPRINT,stamp,stamp-CACHE_SECONDS))
            row=c.fetchone()
            if row: return {'status':'CACHE_HIT','payload':json.loads(row[0])}
            c.execute('SELECT 1 FROM keepa_commissioning_requests WHERE id=%s',(eid,))
            if c.fetchone(): return {'status':'DUPLICATE_BLOCKED'}
            c.execute('SELECT COUNT(*),COALESCE(SUM(GREATEST(reserved,COALESCE(actual,0))),0) FROM keepa_commissioning_requests WHERE day=%s',(day,))
            count,used=c.fetchone()
            if count>=MAX_CALLS or used+RESERVE>MAX_TOKENS: return {'status':'BUDGET_BLOCKED'}
            c.execute("INSERT INTO keepa_commissioning_requests(id,day,fingerprint,created,reserved,state) VALUES (%s,%s,%s,%s,%s,'CLAIMED')",(eid,day,FINGERPRINT,stamp,RESERVE))
            return {'status':'RESERVED','id':eid}
    def finish(self,eid,state,actual=None,payload=None):
        if state not in ('COMPLETE','UNCERTAIN','OVERRUN','BALANCE_BLOCKED'): raise ValueError('invalid settlement')
        with self.conn,self.conn.cursor() as c:
            c.execute("UPDATE keepa_commissioning_requests SET state=%s,actual=%s,payload=%s WHERE id=%s AND state='CLAIMED'",(state,actual,json.dumps(payload) if payload is not None else None,eid))
            if c.rowcount!=1: raise RuntimeError('SETTLEMENT_BLOCKED')

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def https_request(key, endpoint):
    """Fixed host, TLS validation, no redirect, no proxy, bounded response. Never log URLs."""
    if not isinstance(key,str) or not key or len(key)>256 or not key.isascii() or not key.isalnum(): raise ValueError('INVALID_KEY_FORMAT')
    if endpoint not in ('token','query'): raise ValueError('INVALID_ENDPOINT')
    params={'key':key}; body=None
    if endpoint=='query':
        params['domain']=DOMAIN; body=json.dumps(selection(),separators=(',',':')).encode()
    req=urllib.request.Request('https://api.keepa.com/'+endpoint+'?'+urllib.parse.urlencode(params),data=body,headers={'Accept':'application/json','Content-Type':'application/json','Accept-Encoding':'identity'})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        with opener.open(req,timeout=15) as response:
            if response.status!=200: raise ValueError('HTTP_STATUS')
            raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES: raise ValueError('RESPONSE_TOO_LARGE')
            return raw
    except Exception:
        raise RuntimeError('PROVIDER_REQUEST_FAILED') from None

def commission(ledger, key, now, request, *, simulated=True):
    # Real operation is deliberately impossible in this release, even with a key.
    if not simulated or request is https_request: return {'status':'LIVE_DISABLED'}
    claim=ledger.claim(now)
    if claim['status']!='RESERVED': return claim
    eid=claim['id']; actual=None; payload=None; state='UNCERTAIN'
    try:
        balance=json.loads(request(key,'token'))
        if not isinstance(balance,dict) or balance.get('error') is not None or type(balance.get('tokensLeft')) is not int or balance.get('tokensConsumed')!=0: raise ValueError('INVALID_BALANCE')
        if balance['tokensLeft']<RESERVE: state='BALANCE_BLOCKED'; actual=0
        else:
            raw=request(key,'query'); result=normalize(raw); actual=result['simulated_tokens_consumed']
            if actual is None: raise ValueError('UNKNOWN_COST')
            state='OVERRUN' if actual>RESERVE else 'COMPLETE'
            if state=='COMPLETE': payload=result
    except Exception:
        state='UNCERTAIN'; payload=None
    ledger.finish(eid,state,actual,payload)
    return {'status':state,'reported_simulated_tokens':actual,'payload':payload}
