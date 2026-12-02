"""Synthetic outbox delivery worker. No dashboard, marketplace or migration routes."""
import hmac
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from phase42_permanent import deliver_one, pg_transaction, RECIPIENT
from brevo_reporting import send_report, configuration_status
from brevo_diagnostic import diagnose
from secure_database import connection_parameters

LOCK = Lock()
PATHS = ('/preflight', '/deliver')

def authorized(header, env):
    token = env.get('PHASE42_RENDER_TOKEN', '')
    return bool(re.fullmatch(r'[A-Za-z0-9_-]{43,128}', token)) and hmac.compare_digest(header.encode(), ('Bearer '+token).encode())

def dispatch(path, header, env, *, tx=None, sender=send_report, probe=diagnose):
    if path not in PATHS: return 404, {'status':'NOT_FOUND'}
    if not authorized(header, env): return 401, {'status':'UNAUTHORIZED'}
    if env.get('PHASE42_RENDER_DELIVERY_ENABLED') != 'true': return 403, {'status':'DISABLED'}
    if env.get('REPORT_RECIPIENT_EMAIL') != RECIPIENT or env.get('BREVO_SENDER_EMAIL') != RECIPIENT or not all(configuration_status(env).values()):
        return 503, {'status':'EMAIL_CONFIGURATION_INVALID'}
    if not LOCK.acquire(blocking=False): return 409, {'status':'BUSY'}
    try:
        pre = probe(env)
        ready = pre.get('account',{}).get('category') == 'PASS' and pre.get('senders',{}).get('category') == 'PASS' and pre.get('sender_status') == 'ACTIVE'
        if path == '/preflight' or not ready:
            # Diagnostic implementation returns only fixed categories and booleans.
            return (200 if ready else 503), {'status':'PREFLIGHT_PASS' if ready else 'PREFLIGHT_FAILED','diagnostic':pre}
        if env.get('PHASE42_EMAIL_ENABLED') != 'true': return 403, {'status':'SEND_DISABLED'}
        if tx is None:
            if connection_parameters('ingestion',env)['user'] != 'monitor_delivery':
                return 503, {'status':'DELIVERY_ROLE_REQUIRED'}
            tx = lambda role: pg_transaction(role,env)
        errors=[]
        def sanitized_sender(subject,body,env):
            try: return sender(subject,body,env=env)
            except Exception as exc:
                match = re.match(r'^Brevo API request rejected: HTTP ([0-9]{3});',str(exc))
                errors.append('HTTP_'+match.group(1) if match else 'TRANSPORT_OR_RESPONSE_UNCONFIRMED')
                raise
        states=[]
        for _ in range(3):
            state=deliver_one(tx,env,sanitized_sender); states.append(state)
            if state != 'ACCEPTED': break
        return (502 if 'UNCONFIRMED' in states else 200), {'status':'DELIVERY_UNCONFIRMED' if 'UNCONFIRMED' in states else 'COMPLETE','email':states,'errors':errors}
    except Exception:
        return 503, {'status':'OPERATION_UNCONFIRMED_RECONCILE_LEDGER'}
    finally: LOCK.release()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,data):
        raw=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        self.reply(200,{'status':'OK'}) if self.path=='/health' else self.reply(405,{'status':'METHOD_NOT_ALLOWED'})
    def do_POST(self):
        if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Length','0')!='0':
            return self.reply(400,{'status':'BODY_NOT_ALLOWED'})
        self.reply(*dispatch(self.path,self.headers.get('Authorization',''),os.environ))
    def setup(self):
        super().setup(); self.connection.settimeout(10)

if __name__=='__main__':
    ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','10000'))),Handler).serve_forever()
