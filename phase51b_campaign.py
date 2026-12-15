"""Offline integrated campaign; no real HTTP, credentials or production CLI."""
import datetime as dt
import hashlib
import json
from pathlib import Path
from phase51b_keepa import selection, normalize, DOMAIN
from phase51b_budget import MAX_CALLS, MAX_TOKENS, RESERVE
from phase51b_research_plan import utc
from phase51b_transport import PgLedger


def query_for(campaign, now, job_id):
    plan=campaign.plan(now)
    if plan['status']!='OFFLINE_PLAN_READY': raise ValueError(plan['status'])
    job=next((j for j in plan['jobs'] if j['job_id']==job_id),None)
    if job is None: raise ValueError('JOB_NOT_AUTHORIZED')
    q=selection(); q.update(rootCategory=[job['category_id']],page=job['page'])
    if (q['page']+1)*q['perPage']>10000: raise ValueError('PAGE_LIMIT')
    return q


def fingerprint(q):
    return hashlib.sha256(json.dumps({'domain':DOMAIN,'selection':q},sort_keys=True,separators=(',',':')).encode()).hexdigest()


class CampaignLedger(PgLedger):
    def reserve(self, campaign, now, job_id):
        now=utc(now); q=query_for(campaign,now,job_id); fp=fingerprint(q)
        day=now.date(); stamp=int(now.timestamp()); eid=f'{day}:{fp}'
        with self.conn,self.conn.cursor() as c:
            c.execute('LOCK TABLE public.keepa_commissioning_requests IN EXCLUSIVE MODE')
            c.execute("SELECT 1 FROM public.keepa_commissioning_requests WHERE state IN ('CLAIMED','UNCERTAIN','OVERRUN') LIMIT 1")
            if c.fetchone(): return {'status':'REVIEW_REQUIRED'}
            c.execute('SELECT state FROM public.keepa_commissioning_requests WHERE day=%s AND fingerprint=%s',(day,fp))
            if c.fetchone(): return {'status':'DUPLICATE_BLOCKED'}
            c.execute('SELECT COUNT(*),COALESCE(SUM(GREATEST(reserved,COALESCE(actual,0))),0) FROM public.keepa_commissioning_requests WHERE day=%s',(day,))
            count,used=c.fetchone()
            if count>=MAX_CALLS or used+RESERVE>MAX_TOKENS: return {'status':'BUDGET_BLOCKED'}
            c.execute("INSERT INTO public.keepa_commissioning_requests(id,day,fingerprint,created,reserved,state) VALUES (%s,%s,%s,%s,%s,'CLAIMED')",(eid,day,fp,stamp,RESERVE))
        return {'status':'RESERVED','id':eid,'query':q}

    def catalog(self,campaign,now):
        now=utc(now)
        if campaign.plan(now)['status']!='OFFLINE_PLAN_READY': return {'status':'DATA_WITHHELD','candidates':None}
        # Only simulated campaign payloads, with exact campaign identity. No provider data exported.
        with self.conn,self.conn.cursor() as c:
            c.execute("SELECT payload,created FROM public.keepa_commissioning_requests WHERE state='COMPLETE' AND created >= %s AND created <= %s ORDER BY created,id",(int(campaign.start.timestamp()),int(now.timestamp())))
            rows=c.fetchall()
        seen={}
        for raw,stamp in rows:
            if not raw: continue
            p=json.loads(raw)
            if p.get('campaign')!=identity(campaign) or p.get('mode')!='SIMULATED_CAMPAIGN': continue
            for row in p['result']['products']:
                a=row['asin']; seen[a]={'asin':a,'first_seen':seen.get(a,{}).get('first_seen',stamp),'last_seen':stamp,'commercial_eligible':False,'evidence_kind':'SIMULATED'}
        return {'status':'SIMULATED_CATALOG','candidates':list(seen.values()),'unique_asins':len(seen)}


def identity(campaign):
    return hashlib.sha256(json.dumps([campaign.start.isoformat(),campaign.end.isoformat(),campaign.categories],separators=(',',':')).encode()).hexdigest()


def simulate_job(ledger,campaign,now,job_id,raw,*,balance=30,simulated=True):
    # No transport callback accepted. Only fixture bytes. Real dispatch intentionally unavailable.
    if simulated is not True: return {'status':'LIVE_DISABLED'}
    try: claim=ledger.reserve(campaign,now,job_id)
    except ValueError as e: return {'status':str(e)}
    if claim['status']!='RESERVED': return claim
    state='UNCERTAIN'; actual=None; payload=None
    try:
        if type(balance) is not int or balance<0: raise ValueError('INVALID_BALANCE')
        if balance<RESERVE: state='BALANCE_BLOCKED'; actual=0
        else:
            result=normalize(raw); actual=result['simulated_tokens_consumed']
            if actual is None: raise ValueError('UNKNOWN_COST')
            state='OVERRUN' if actual>RESERVE else 'COMPLETE'
            if state=='COMPLETE': payload={'campaign':identity(campaign),'mode':'SIMULATED_CAMPAIGN','query':claim['query'],'result':result}
    except Exception: state='UNCERTAIN'; payload=None
    ledger.finish(claim['id'],state,actual,payload)
    return {'status':state,'simulated_tokens':actual,'live_enabled':False}
