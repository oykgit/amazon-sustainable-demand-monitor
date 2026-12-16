"""Offline product-history retrieval contract. No HTTP or production entry point."""
import hashlib
import json
import re
from phase51b_campaign import CampaignLedger, identity
from phase51b_research_plan import utc
from phase51b_budget import MAX_CALLS, MAX_TOKENS
from phase51c_assessment import screen

HISTORY_RESERVE = 12
HISTORY_MAX_CALLS = 1
MAX_ASINS = 10
MAX_BYTES = 8 * 1024 * 1024
PREFIX = 'history:'

def request_spec(asins):
    if not isinstance(asins,(list,tuple)) or not 1<=len(asins)<=MAX_ASINS or any(not isinstance(a,str) or not re.fullmatch('[A-Z0-9]{10}',a) for a in asins) or len(set(asins))!=len(asins):
        raise ValueError('INVALID_ASINS')
    return {'endpoint':'product','method':'GET','params':{'domain':2,'asin':','.join(sorted(asins)),'history':1,'days':400}}

def fp(spec):
    return PREFIX+hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def parse_response(raw,asins,now):
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES: raise ValueError('INVALID_RESPONSE_SIZE')
    obj=json.loads(raw)
    if not isinstance(obj,dict) or obj.get('error') is not None or type(obj.get('tokensConsumed')) is not int or obj['tokensConsumed']<0: raise ValueError('INVALID_ENVELOPE')
    cost=obj['tokensConsumed']; rows=obj.get('products')
    if not isinstance(rows,list) or len(rows)>len(asins): raise ValueError('INVALID_PRODUCTS')
    seen=set(); results=[]
    for row in rows:
        if not isinstance(row,dict) or row.get('asin') not in asins or row['asin'] in seen or row.get('domainId')!=2: raise ValueError('INVALID_PRODUCT_IDENTITY')
        seen.add(row['asin']); results.append(screen(row,now))
    return {'assessments':results,'missing_asins':sorted(set(asins)-seen),'simulated_tokens':cost}

class HistoryLedger(CampaignLedger):
    def reserve_history(self,campaign,now):
        now=utc(now); plan=campaign.plan(now)
        if plan['status']!='OFFLINE_PLAN_READY': return {'status':plan['status']}
        day=now.date(); stamp=int(now.timestamp()); cid=identity(campaign)
        with self.conn,self.conn.cursor() as c:
            c.execute('LOCK TABLE public.keepa_commissioning_requests IN EXCLUSIVE MODE')
            c.execute("SELECT 1 FROM public.keepa_commissioning_requests WHERE state IN ('CLAIMED','UNCERTAIN','OVERRUN') LIMIT 1")
            if c.fetchone(): return {'status':'REVIEW_REQUIRED'}
            c.execute('SELECT COUNT(*),COALESCE(SUM(GREATEST(reserved,COALESCE(actual,0))),0),COUNT(*) FILTER (WHERE fingerprint LIKE %s) FROM public.keepa_commissioning_requests WHERE day=%s',(PREFIX+'%',day))
            count,used,hist=c.fetchone()
            if count>=MAX_CALLS or used+HISTORY_RESERVE>MAX_TOKENS or hist>=HISTORY_MAX_CALLS: return {'status':'BUDGET_BLOCKED'}
            c.execute("SELECT payload,created FROM public.keepa_commissioning_requests WHERE state='COMPLETE' AND created >= %s AND created <= %s ORDER BY created,id",(int(campaign.start.timestamp()),stamp))
            discovered={}; done=set()
            for raw,t in c.fetchall():
                if not raw: continue
                p=json.loads(raw)
                if p.get('campaign')!=cid: continue
                if p.get('mode')=='SIMULATED_CAMPAIGN':
                    for row in p['result']['products']: discovered.setdefault(row['asin'],t)
                elif p.get('mode')=='SIMULATED_HISTORY':
                    done.update(p['requested_asins'])
            # Oldest unresearched candidates first. No unsupported popularity estimates.
            batch=sorted(set(discovered)-done,key=lambda a:(discovered[a],a))[:MAX_ASINS]
            if not batch: return {'status':'NO_NEW_CANDIDATES'}
            spec=request_spec(batch); fingerprint=fp(spec); eid=f'{day}:{fingerprint}'
            c.execute('SELECT 1 FROM public.keepa_commissioning_requests WHERE id=%s',(eid,))
            if c.fetchone(): return {'status':'DUPLICATE_BLOCKED'}
            c.execute("INSERT INTO public.keepa_commissioning_requests(id,day,fingerprint,created,reserved,state) VALUES (%s,%s,%s,%s,%s,'CLAIMED')",(eid,day,fingerprint,stamp,HISTORY_RESERVE))
        return {'status':'RESERVED','id':eid,'asins':batch,'spec':spec}

    def history_catalog(self,campaign,now):
        now=utc(now)
        if campaign.plan(now)['status']!='OFFLINE_PLAN_READY': return {'status':'DATA_WITHHELD','assessments':None}
        with self.conn,self.conn.cursor() as c:
            c.execute("SELECT payload FROM public.keepa_commissioning_requests WHERE state='COMPLETE' AND fingerprint LIKE %s AND created BETWEEN %s AND %s ORDER BY created,id",(PREFIX+'%',int(campaign.start.timestamp()),int(now.timestamp())))
            rows=c.fetchall()
        results=[]; missing=[]
        for (raw,) in rows:
            if not raw: continue
            p=json.loads(raw)
            if p.get('campaign')==identity(campaign) and p.get('mode')=='SIMULATED_HISTORY':
                results.extend(p['result']['assessments']); missing.extend(p['result']['missing_asins'])
        return {'status':'SIMULATED_HISTORY_CATALOG','assessments':results,'missing_asins':missing}

def simulate_history(ledger,campaign,now,raw,*,balance=30,simulated=True):
    if simulated is not True: return {'status':'LIVE_DISABLED'}
    now=utc(now)
    if campaign.plan(now)['status']!='OFFLINE_PLAN_READY': return {'status':campaign.plan(now)['status']}
    claim=ledger.reserve_history(campaign,now)
    if claim['status']!='RESERVED': return claim
    state='UNCERTAIN'; actual=None; payload=None
    try:
        if type(balance) is not int or balance<0: raise ValueError('INVALID_BALANCE')
        if balance<HISTORY_RESERVE: state='BALANCE_BLOCKED'; actual=0
        else:
            result=parse_response(raw,claim['asins'],now); actual=result['simulated_tokens']
            state='OVERRUN' if actual>HISTORY_RESERVE else 'COMPLETE'
            if state=='COMPLETE': payload={'mode':'SIMULATED_HISTORY','campaign':identity(campaign),'requested_asins':claim['asins'],'result':result}
    except Exception: state='UNCERTAIN'; payload=None
    ledger.finish(claim['id'],state,actual,payload)
    return {'status':state,'simulated_tokens':actual,'live_enabled':False}
