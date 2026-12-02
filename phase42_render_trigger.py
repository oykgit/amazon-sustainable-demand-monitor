"""Invoke fixed Render worker over HTTPS; no redirects, no secrets in output."""
import json, os, re, sys
from urllib.request import Request, build_opener
from urllib.error import HTTPError
from brevo_diagnostic import NoRedirect

def trigger(env, mode, opener=None):
    url=env.get('PHASE42_RENDER_URL',''); token=env.get('PHASE42_RENDER_TOKEN','')
    if mode not in ('preflight','deliver') or not re.fullmatch(r'https://[a-z0-9][a-z0-9-]*\.onrender\.com',url) or not re.fullmatch(r'[A-Za-z0-9_-]{43,128}',token):
        raise ValueError('INVALID_WORKER_CONFIGURATION')
    req=Request(url+'/'+mode, data=b'',headers={'Authorization':'Bearer '+token,'Accept':'application/json'},method='POST')
    try:
        with (opener or build_opener(NoRedirect()).open)(req,timeout=240) as r:
            data=json.loads(r.read(16385)); return {'http_status':r.status,'status':data.get('status'),'email':data.get('email',[]),'diagnostic':data.get('diagnostic',{})}
    except HTTPError as e:
        # Worker never returns provider bodies; only local status and diagnostic categories.
        try:
            data=json.loads(e.read(16385)); return {'http_status':e.code,'status':data.get('status'),'diagnostic':data.get('diagnostic',{}),'errors':data.get('errors',[])}
        finally:e.close()
    except Exception: return {'http_status':None,'status':'TRIGGER_UNCONFIRMED_CHECK_LEDGER'}

if __name__=='__main__':
    result=trigger(os.environ,sys.argv[1]); print(json.dumps(result,indent=2)); sys.exit(0 if result['http_status']==200 else 1)
