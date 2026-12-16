"""Offline customer intelligence contract and architecture inventory. No network or DB writes."""
import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

MODULES = {'phase51b_keepa.py':'discovery', 'phase51c_retrieval.py':'historical retrieval and budget', 'phase51d_storage.py':'simulation evidence', 'migrations/phase51d_evidence.sql':'existing schema', 'phase51e_commercial.py':'economics', 'phase50e_supplier.py':'supplier assessment', 'phase51f_reporting.py':'reporting', 'phase50g_notifications.py':'notification ledger', 'phase50f_streamlit.py':'dashboard', 'phase51g_operation.py':'orchestration', 'phase51h_acceptance.py':'core acceptance', 'MASTER_SPEC_Customer_Intelligence_Addendum.md':'requirements'}
SOURCES = {
 'AMAZON_FEEDBACK': {'kind':'AGGREGATE_TOPIC','uk_documented':True,'ireland_documented':False,'refresh':'weekly','trend_months':6,'roles':['Selling Partner Insights','Brand Analytics'],'full_reviews':False,'cost_eur':None,'retention_days':None,'authorized':False,'reference':'https://developer-docs.amazon.com/sp-api/docs/customer-feedback-api'},
 'LICENSED_REVIEW_PROVIDER': {'kind':'INDIVIDUAL_REVIEW','uk_documented':None,'ireland_documented':None,'cost_eur':None,'retention_days':None,'authorized':False},
 'KEEPA': {'kind':'RATING_HISTORY_ONLY','cost_eur':None,'retention_days':None,'authorized':False,'reference':'https://keepa.com/api-docs/'}
}
KINDS = {'INDIVIDUAL_REVIEW','AGGREGATE_TOPIC'}
REQUIRED = {'marketplace','asin','kind','source','source_id','collected','expires','period_start','period_end','evidence_kind','payload'}

def stamp(s):
    if not isinstance(s,str): raise ValueError('timestamp required')
    v=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
    if v.tzinfo is None: raise ValueError('timezone required')
    return v.astimezone(dt.timezone.utc)

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False,ensure_ascii=False)

def validate(row,now):
    if not isinstance(row,dict) or set(row)!=REQUIRED: raise ValueError('invalid contract')
    if row['evidence_kind']!='SIMULATED' or row['source']!='fixture:phase52': raise ValueError('live evidence blocked')
    if row['marketplace']!='UK' or not isinstance(row['asin'],str) or not re.fullmatch('[A-Z0-9]{10}',row['asin']): raise ValueError('identity')
    if row['kind'] not in KINDS or not isinstance(row['source_id'],str) or not re.fullmatch('[A-Za-z0-9:_-]{1,128}',row['source_id']): raise ValueError('source identity')
    a,b,c,d=map(stamp,(row['period_start'],row['period_end'],row['collected'],row['expires']))
    if not a<=b<=c<=stamp(now)<d: raise ValueError('invalid evidence window')
    p=row['payload']
    if not isinstance(p,dict): raise ValueError('payload')
    if row['kind']=='INDIVIDUAL_REVIEW':
        if set(p)!={'rating','text','language'} or type(p['rating']) is not int or not 1<=p['rating']<=5: raise ValueError('review fields')
        if not isinstance(p['text'],str) or not 0<len(p['text'])<=10000 or p['language']!='en': raise ValueError('review content')
    else:
        if set(p)!={'topic','sentiment','mentions','denominator','denominator_definition'} or p['sentiment'] not in ('POSITIVE','NEGATIVE'): raise ValueError('topic fields')
        if not isinstance(p['topic'],str) or not 0<len(p['topic'])<=500: raise ValueError('topic')
        for k in ('mentions','denominator'):
            if p[k] is not None and (type(p[k]) is not int or p[k]<0): raise ValueError('count')
        if p['denominator'] is not None and (p['denominator']==0 or p['mentions'] is None or p['mentions']>p['denominator'] or not isinstance(p['denominator_definition'],str) or not p['denominator_definition'].strip()): raise ValueError('denominator')
        if p['denominator'] is None and p['denominator_definition'] is not None: raise ValueError('unknown denominator')
    identity={k:row[k] for k in ('marketplace','asin','kind','source','source_id')}
    return {'identity':hashlib.sha256(canonical(identity).encode()).hexdigest(),'digest':hashlib.sha256(canonical(row).encode()).hexdigest(),'kind':row['kind'],'commercial_eligible':False,'review_count':1 if row['kind']=='INDIVIDUAL_REVIEW' else None}

def inventory(root):
    root=Path(root)
    files={}
    for name,purpose in MODULES.items():
        p=root/name
        if not p.is_file() or not p.stat().st_size: raise ValueError('missing component: '+name)
        files[name]={'purpose':purpose,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    return files

def report(root):
    return {'status':'OFFLINE_CUSTOMER_ARCHITECTURE_READY','inventory':inventory(root),'sources':SOURCES,'live_enabled':False,'production_ready':False,'purchases_enabled':False,'provider_requests':0,'production_writes':0,'emails_sent':0,'authorized_spend_eur':0,'reviews_analysed':None,'activation_blockers':['provider permissions and contract','competitor access','rate and cost ceilings','retention and deletion including derived data','production migration and roles','review acquisition and evaluation','scheduler and reporting integration']}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',default='.'); p.add_argument('--output',required=True); a=p.parse_args()
    r=report(a.root); Path(a.output).write_text(json.dumps(r,indent=2)+'\n'); print(r['status'])
