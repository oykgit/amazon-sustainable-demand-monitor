"""Bounded, read-only discovery through an explicitly authorized JSON feed."""
import argparse, datetime as dt, hashlib, json, os, re, urllib.request, urllib.parse
from pathlib import Path

MAX_BYTES = 262144
MAX_ROWS = 100
SAFE_CATEGORIES = {'household_accessories', 'office_accessories', 'storage_accessories'}
EXCLUDED = {'food','drink','supplement','medicine','ingestible'}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def fetch(url, host):
    p = urllib.parse.urlsplit(url)
    if (p.scheme != 'https' or p.hostname != host or not host or p.username or p.password
            or p.port not in (None,443) or p.fragment or not re.fullmatch(r'[a-zA-Z0-9.-]+',host)
            or '.' not in host or host.endswith(('.local','.internal'))):
        raise ValueError('Feed endpoint not approved')
    # No redirects or environment proxy. Operator must approve a public provider endpoint.
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request(url, headers={'Accept':'application/json'}), timeout=15) as response:
        if response.status != 200 or response.headers.get_content_type() != 'application/json':
            raise ValueError('Unexpected response')
        raw = response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES: raise ValueError('Response too large')
    return raw

def normalize(raw, now, live=False):
    if len(raw)>MAX_BYTES: raise ValueError('Response too large')
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get('schema')!='phase50b-feed-v1' or data.get('marketplace')!='Amazon UK':
        raise ValueError('Unsupported feed contract')
    rows=data.get('products')
    if not isinstance(rows,list) or len(rows)>MAX_ROWS: raise ValueError('Invalid product count')
    seen={}; conflicts=set(); invalid=0
    for r in rows:
        if not isinstance(r,dict): invalid+=1; continue
        asin=r.get('asin'); title=r.get('title'); cat=r.get('category'); ingest=r.get('ingestible')
        if not isinstance(asin,str) or not re.fullmatch(r'[A-Z0-9]{10}',asin) or not isinstance(title,str) or not title.strip() or len(title)>250 or any(ord(c)<32 for c in title):
            invalid+=1; continue
        if not isinstance(cat,str) or len(cat)>80: cat='unknown'
        status=('EXCLUDED_INGESTIBLE' if ingest is True or cat in EXCLUDED or re.search(r'\b(food|edible|supplement|vitamin|capsules|drink|tea|coffee|medicine|gummies)\b',title,re.I) else 'DISCOVERY_CANDIDATE' if ingest is False and cat in SAFE_CATEGORIES else 'PENDING_CLASSIFICATION')
        row=dict(asin=asin,title=title,category=cat,status=status,evidence_kind='PROVIDER_REPORTED_UNVERIFIED' if live else 'SIMULATED',marketplace='Amazon UK',collected_at=now if live else None,verified_opportunity=False)
        if asin in seen and seen[asin]!=row: conflicts.add(asin)
        else: seen[asin]=row
    for asin in conflicts: seen[asin]['status']='PENDING_CONFLICT'
    return dict(products=sorted(seen.values(),key=lambda x:x['asin']),invalid_rows=invalid,duplicate_rows=len(rows)-invalid-len(seen),conflicting_ids=len(conflicts),source_sha256=hashlib.sha256(raw).hexdigest())

def run(mode, fixture, env, fetcher=fetch):
    report=dict(phase='5.0B',mode=mode, status='BLOCKED',network_attempts=0,paid_calls_authorized=0, database_writes=0, emails_sent=0, orders_placed=0,verified_live_opportunities=0,production_ready=False,purchases_enabled=False,commercial_reporting_enabled=False, scheduler_commissioned=False)
    if mode=='live':
        if any(env.get(k)!='true' for k in ('PHASE50B_LIVE_ENABLED','PHASE50B_FEED_AUTHORIZED','PHASE50B_ZERO_COST_CONFIRMED')) or not env.get('PHASE50B_FEED_URL') or not env.get('PHASE50B_FEED_HOST'):
            report['reason']='Explicit feed authorization, zero-cost confirmation and endpoint required'; return report
        report['network_attempts']=1
        try: raw=fetcher(env['PHASE50B_FEED_URL'],env['PHASE50B_FEED_HOST'])
        except Exception: report['status']='PROVIDER_ERROR'; report['reason']='Request failed; no retry'; return report
    elif mode=='offline': raw=fixture.read_bytes()
    else: raise ValueError('Invalid mode')
    try: report.update(normalize(raw,dt.datetime.now(dt.timezone.utc).isoformat(),mode=='live'))
    except (ValueError,TypeError,UnicodeError): report['status']='INVALID_FEED'; return report
    report['status']='LIVE_DISCOVERY_COLLECTED_UNVERIFIED' if mode=='live' else 'OFFLINE_DISCOVERY_READY'
    report['candidate_count']=sum(r['status']=='DISCOVERY_CANDIDATE' for r in report['products'])
    return report

def main():
    p=argparse.ArgumentParser(); p.add_argument('--mode',choices=['offline','live'],default='offline'); p.add_argument('--fixture',type=Path,default=Path('fixtures/phase50b/feed.json')); p.add_argument('--output',type=Path,required=True); a=p.parse_args()
    r=run(a.mode,a.fixture,os.environ); a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(r,indent=2)+'\n'); print(r['status']); return 0 if r['status'] in ('OFFLINE_DISCOVERY_READY','LIVE_DISCOVERY_COLLECTED_UNVERIFIED') else 1
if __name__=='__main__': raise SystemExit(main())
