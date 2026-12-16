"""Offline Amazon feedback acquisition rehearsal. No network implementation."""
import argparse, datetime as dt, hashlib, json, re, sqlite3
from pathlib import Path
from phase52_architecture import stamp, canonical, validate
MARKET='A1F83G8C2ARO7P'
HOST='https://sellingpartnerapi-eu.amazon.com'
DAILY_LIMIT=4
MAX_BYTES=262144

def request(asin, child_verified, marketplace='UK', sort='MENTIONS'):
    if marketplace!='UK' or child_verified is not True or not isinstance(asin,str) or not re.fullmatch('[A-Z0-9]{10}',asin): raise ValueError('identity or child status')
    if sort not in ('MENTIONS','STAR_RATING_IMPACT'): raise ValueError('sort')
    return {'method':'GET','url':HOST+'/customerFeedback/2024-06-01/items/'+asin+'/reviews/topics','params':{'marketplaceId':MARKET,'sortBy':sort},'asin':asin}

def map_topics(req, body, now):
    if not isinstance(body,bytes) or len(body)>MAX_BYTES: raise ValueError('response size')
    def pairs(items):
        d={}
        for k,v in items:
            if k in d: raise ValueError('duplicate JSON key')
            d[k]=v
        return d
    b=json.loads(body,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite')))
    if b['asin']!=req['asin'] or b['marketplaceId']!=MARKET or b['countryCode']!='GB': raise ValueError('response identity')
    start,end=map(stamp,(b['dateRange']['startDate'],b['dateRange']['endDate']))
    t=stamp(now)
    if not start<=end<=t or t-end>dt.timedelta(days=14): raise ValueError('stale or invalid period')
    rows=[]; seen=set()
    for key,sent in [('positiveTopics','POSITIVE'),('negativeTopics','NEGATIVE')]:
        topics=b['topics'][key]
        if not isinstance(topics,list) or len(topics)>10: raise ValueError('topic limit')
        for topic in topics:
            name=topic['topic']; count=topic['asinMetrics']['numberOfMentions']
            if not isinstance(name,str) or not name.strip() or len(name)>500 or type(count) is not int or count<0: raise ValueError('topic metrics')
            # Conservative allowlist for simulated topic labels, never persist snippets.
            if not re.fullmatch(r'[A-Za-z0-9 /&(),.-]+',name): raise ValueError('topic label')
            key2=(sent,name.casefold().strip())
            if key2 in seen: raise ValueError('duplicate topic')
            seen.add(key2)
            ident=hashlib.sha256(canonical([req['asin'],start.isoformat(),end.isoformat(),*key2]).encode()).hexdigest()
            row={'marketplace':'UK','asin':req['asin'],'kind':'AGGREGATE_TOPIC','source':'fixture:phase52','source_id':ident,'collected':t.isoformat(),'expires':(t+dt.timedelta(days=7)).isoformat(),'period_start':start.isoformat(),'period_end':end.isoformat(),'evidence_kind':'SIMULATED','payload':{'topic':name,'sentiment':sent,'mentions':count,'denominator':None,'denominator_definition':None}}
            validate(row,now); rows.append(row)
    return rows

class Ledger:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=10,isolation_level=None)
        self.db.execute('CREATE TABLE IF NOT EXISTS feedback_requests (id TEXT PRIMARY KEY, ts INTEGER NOT NULL, day TEXT NOT NULL, state TEXT NOT NULL, payload TEXT)')
    def close(self): self.db.close()
    def acquire(self,asin,child_verified,now,fixture,status=200,live=False,authorized=False,marketplace='UK'):
        if live is not False or authorized is not True: return {'status':'BLOCKED'}
        req=request(asin,child_verified,marketplace); t=stamp(now); ts=int(t.timestamp()); day=t.date().isoformat()
        self.db.execute('BEGIN IMMEDIATE')
        try:
            if self.db.execute("SELECT 1 FROM feedback_requests WHERE state IN ('CLAIMED','UNCERTAIN') LIMIT 1").fetchone(): result='UNCERTAIN_BLOCKED'
            elif self.db.execute('SELECT 1 FROM feedback_requests WHERE ts>? LIMIT 1',(ts,)).fetchone(): result='CLOCK_BLOCKED'
            elif self.db.execute('SELECT 1 FROM feedback_requests WHERE id LIKE ? AND ts>? LIMIT 1',(asin+':%',ts-604800)).fetchone(): result='DUPLICATE_BLOCKED'
            elif self.db.execute('SELECT count(*) FROM feedback_requests WHERE day=?',(day,)).fetchone()[0]>=DAILY_LIMIT: result='BUDGET_BLOCKED'
            else:
                ident=asin+':'+str(ts); self.db.execute('INSERT INTO feedback_requests VALUES (?,?,?,?,NULL)',(ident,ts,day,'CLAIMED')); result=None
            self.db.commit()
        except BaseException: self.db.rollback(); raise
        if result: return {'status':result}
        try:
            if status==204: rows=[]; outcome='NO_DATA'
            elif status==200: rows=map_topics(req,fixture,now); outcome='COMPLETE' if rows else 'NO_DATA'
            else: raise ValueError('non-success')
            payload=canonical(rows)
        except Exception:
            self.db.execute("UPDATE feedback_requests SET state='UNCERTAIN' WHERE id=? AND state='CLAIMED'",(ident,)); return {'status':'UNCERTAIN'}
        self.db.execute('UPDATE feedback_requests SET state=?,payload=? WHERE id=? AND state=\'CLAIMED\'',(outcome,payload,ident))
        return {'status':outcome,'rows':rows,'individual_reviews':None}

def fixture(asin='TEST000001'):
    return json.dumps({'asin':asin,'marketplaceId':MARKET,'countryCode':'GB','dateRange':{'startDate':'2026-06-15T00:00:00Z','endDate':'2026-12-15T00:00:00Z'},'topics':{'positiveTopics':[{'topic':'Comfortable grip','asinMetrics':{'numberOfMentions':18},'reviewSnippets':['synthetic excerpt']}],'negativeTopics':[{'topic':'Weak handle','asinMetrics':{'numberOfMentions':12}},{'topic':'Packaging damage','asinMetrics':{'numberOfMentions':8}}]}}).encode()

def demo():
    l=Ledger(':memory:'); now='2026-12-16T00:00:00Z'
    try:
        a=l.acquire('TEST000001',True,now,fixture(),authorized=True); b=l.acquire('TEST000001',True,now,fixture(),authorized=True)
        assert a['status']=='COMPLETE' and b['status']=='DUPLICATE_BLOCKED'
        return {'status':'OFFLINE_CUSTOMER_ACQUISITION_READY','first':a,'replay':b,'provider_requests':0,'actual_reviews':None,'authorized_spend_eur':0,'live_enabled':False,'production_ready':False,'production_writes':0,'purchases_enabled':False}
    finally: l.close()
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--output',required=True); a=p.parse_args(); r=demo(); Path(a.output).write_text(json.dumps(r,indent=2)+'\n'); print(r['status'])
