"""Offline subscription campaign planner. No network, credentials or production writes."""
import argparse
import datetime as dt
import json
import re
import sqlite3
import tempfile
from pathlib import Path
from phase51b_budget import MAX_CALLS, MAX_TOKENS, RESERVE
from phase51b_keepa import LIMIT, normalize

UTC = dt.timezone.utc

def utc(value):
    if not isinstance(value, dt.datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('OFFSET_REQUIRED')
    return value.astimezone(UTC)

class Campaign:
    def __init__(self, start, end, categories, authorized=False):
        self.start, self.end = utc(start), utc(end)
        if not dt.timedelta(0) < self.end-self.start <= dt.timedelta(days=31):
            raise ValueError('INVALID_BILLING_WINDOW')
        if not isinstance(categories, (list, tuple)) or not categories or len(categories)>100:
            raise ValueError('INVALID_CATEGORIES')
        if any(not isinstance(c,str) or not re.fullmatch(r'[1-9][0-9]{0,19}',c) for c in categories) or len(set(categories))!=len(categories):
            raise ValueError('INVALID_CATEGORY_IDS')
        self.categories=tuple(categories)
        self.authorized=authorized is True
    def plan(self, now):
        now=utc(now)
        base={'live_enabled':False,'provider_requests':0,'jobs':[]}
        if not self.authorized: return dict(base,status='AUTHORIZATION_MISSING')
        if now<self.start: return dict(base,status='NOT_STARTED')
        if now>=self.end: return dict(base,status='EXPIRED')
        day=(now.date()-self.start.date()).days
        jobs=[]
        for slot in range(min(MAX_CALLS,MAX_TOKENS//RESERVE)):
            i=day*MAX_CALLS+slot
            category=self.categories[i%len(self.categories)]
            page=i//len(self.categories)
            jobs.append({'job_id':f'{now.date()}:{category}:{page}', 'category_id':category,'page':page,'page_size':LIMIT,'reserved_tokens':RESERVE,'priority':slot+1,'mode':'SIMULATED_PLAN_ONLY'})
        return dict(base,status='OFFLINE_PLAN_READY',jobs=jobs,day_index=day+1)

class Catalog:
    """Local simulated observations only; never reads provider or production databases."""
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=10)
        self.db.execute('CREATE TABLE IF NOT EXISTS candidates (asin TEXT PRIMARY KEY, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL)')
    def close(self): self.db.close()
    def ingest(self,raw,now):
        stamp=int(utc(now).timestamp()); result=normalize(raw); new=0
        with self.db:
            for row in result['products']:
                asin=row['asin']
                new+=self.db.execute('INSERT OR IGNORE INTO candidates VALUES (?,?,?)',(asin,stamp,stamp)).rowcount
                self.db.execute('UPDATE candidates SET first_seen=MIN(first_seen,?), last_seen=MAX(last_seen,?) WHERE asin=?',(stamp,stamp,asin))
        return {'new':new,'already_known':result['unique_asins']-new,'invalid':result['invalid_rows'],'within_batch_duplicates':result['duplicate_rows']}
    def report(self,now,campaign,retention_verified=False):
        now=utc(now); stamp=int(now.timestamp())
        # No raw provider data or candidates exposed outside the permitted window by default.
        allowed=campaign.authorized and now>=campaign.start and (now<campaign.end or retention_verified is True)
        if not allowed: return {'status':'DATA_WITHHELD','candidates':None,'verified_opportunities':0}
        rows=self.db.execute('SELECT asin,first_seen,last_seen FROM candidates ORDER BY asin').fetchall()
        return {'status':'SIMULATED_CATALOG','candidates':[{'asin':a,'first_seen':f,'last_seen':l,'freshness':'STALE' if stamp-l>=86400 else 'FUTURE' if l>stamp else 'RECENT_DISCOVERY_ONLY','commercial_eligible':False} for a,f,l in rows],'verified_opportunities':0}

def value_assessment(subscription_cents, contribution_cents, realized_profit_cents=None):
    if type(subscription_cents) is not int or subscription_cents<0 or type(contribution_cents) is not int or contribution_cents<=0 or (realized_profit_cents is not None and type(realized_profit_cents) is not int):
        raise ValueError('INVALID_COST_INPUT')
    return {'subscription_cost_cents':subscription_cents,'assumed_contribution_cents':contribution_cents,'break_even_units':(subscription_cents+contribution_cents-1)//contribution_cents,'realized_profit_cents':realized_profit_cents,'renewal_decision':'REVIEW_REQUIRED','currency':'EUR'}

def demo():
    start=dt.datetime(2027,1,1,tzinfo=UTC); end=start+dt.timedelta(days=30)
    c=Campaign(start,end,['101','102','103','104','105','106'],True)
    plans=[c.plan(start+dt.timedelta(days=i)) for i in range(30)]
    jobs=[j for p in plans for j in p['jobs']]
    with tempfile.TemporaryDirectory() as d:
        cat=Catalog(Path(d)/'simulation.sqlite'); raw=Path('fixtures/phase51b/finder.json').read_bytes()
        first=cat.ingest(raw,start); second=cat.ingest(raw,start+dt.timedelta(days=1)); report=cat.report(start+dt.timedelta(days=2),c); expired=cat.report(end,c); cat.close()
    return {'phase':'5.1B.4.2','status':'OFFLINE_RESEARCH_PLAN_READY','simulation':True,'category_ids_are_synthetic':True,'days':30,'planned_jobs':len(jobs),'unique_jobs':len({j['job_id'] for j in jobs}),'maximum_asin_slots':len(jobs)*LIMIT,'planned_finder_token_reservations':len(jobs)*RESERVE,'first_day':plans[0],'last_day':plans[-1],'first_ingest':first,'repeat_ingest':second,'catalog':report,'expiry_plan':c.plan(end),'expiry_catalog':expired,'value_example':value_assessment(4900,350),'provider_requests':0,'actual_tokens_consumed':0,'production_writes':0,'live_enabled':False,'production_ready':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--output',type=Path,required=True); a=p.parse_args(); r=demo(); a.output.write_text(json.dumps(r,indent=2)+'\n'); print(r['status'])
