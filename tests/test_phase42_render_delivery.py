import sqlite3
from contextlib import contextmanager
import pytest
import phase42_render_delivery as w
import phase42_render_trigger as t
import phase42_permanent as p

TOKEN='a'*43
ENV={'PHASE42_RENDER_TOKEN':TOKEN,'PHASE42_RENDER_DELIVERY_ENABLED':'true','PHASE42_EMAIL_ENABLED':'true','BREVO_API_KEY':'fake','BREVO_SENDER_EMAIL':p.RECIPIENT,'REPORT_RECIPIENT_EMAIL':p.RECIPIENT}
HEADER='Bearer '+TOKEN
PASS={'account':{'category':'PASS'},'senders':{'category':'PASS'},'sender_status':'ACTIVE','email_sent':False}
@pytest.fixture
def tx(tmp_path):
    path=tmp_path/'outbox.db'
    class Adapter:
        def __init__(self,c):self.c=c
        def execute(self,s,args=()):return self.c.execute(s.replace('%s','?').replace('phase42_operational.',''),args)
    @contextmanager
    def transaction(role):
        with sqlite3.connect(path) as c:
            c.execute('BEGIN IMMEDIATE');yield Adapter(c)
    with transaction('ingestion') as c:
        c.execute(p.DDL[-1]);p.enqueue(c,'daily','2026-12-01','SYNTHETIC OFFLINE ONLY. test');p.enqueue(c,'system','test','SYNTHETIC OFFLINE ONLY. test')
    return transaction

def invoke(tx,**kw):
    return w.dispatch(kw.pop('path','/deliver'),kw.pop('header',HEADER),kw.pop('env',ENV),tx=tx,probe=kw.pop('probe',lambda env:PASS),**kw)

def forbidden(*a,**k):raise AssertionError('unexpected action')

@pytest.mark.parametrize('header',['','Bearer wrong','Basic '+TOKEN])
def test_auth(header):assert w.dispatch('/deliver',header,ENV,probe=forbidden)[0]==401

def test_disabled():assert w.dispatch('/deliver',HEADER,dict(ENV,PHASE42_RENDER_DELIVERY_ENABLED='false'),probe=forbidden)[0]==403

def test_recipient():assert w.dispatch('/deliver',HEADER,dict(ENV,REPORT_RECIPIENT_EMAIL='wrong@example.org'),probe=forbidden)[0]==503

def test_sender():assert w.dispatch('/deliver',HEADER,dict(ENV,BREVO_SENDER_EMAIL='wrong@example.org'),probe=forbidden)[0]==503

def test_preflight():assert invoke(forbidden,path='/preflight',sender=forbidden)==(200,{'status':'PREFLIGHT_PASS','diagnostic':PASS})

def test_preflight_fail():assert invoke(forbidden,probe=lambda e:{'account':{'category':'AUTHENTICATION_REJECTED'}},sender=forbidden)[0]==503

def test_send_gate():assert invoke(forbidden,env=dict(ENV,PHASE42_EMAIL_ENABLED='false'),sender=forbidden)[0]==403

def test_delivery_dedup(tx):
    calls=[]
    def sender(s,b,env):calls.append(s);return {'accepted':True,'message_id':'test-id'}
    assert invoke(tx,sender=sender)[1]['email']==['ACCEPTED','ACCEPTED','EMPTY']
    assert invoke(tx,sender=sender)[1]['email']==['EMPTY']
    assert len(calls)==2

def test_uncertain(tx):
    def sender(*a,**k):raise RuntimeError('Brevo API request rejected: HTTP 401; error code: secret')
    status,result=invoke(tx,sender=sender)
    assert status==502 and result['errors']==['HTTP_401'] and 'secret' not in str(result)
    with tx('ingestion') as c:assert c.execute("SELECT count(*) FROM phase42_operational.outbox WHERE state='UNCONFIRMED'").fetchone()[0]==1
    assert invoke(tx,sender=lambda *a,**k:{'accepted':True,'message_id':'ok'})[1]['email']==['ACCEPTED','EMPTY']

def test_busy():
    with w.LOCK:assert invoke(forbidden,sender=forbidden)[0]==409

@pytest.mark.parametrize('url',['http://test.onrender.com','https://test.onrender.com/','https://example.com','https://test.onrender.com@evil.com'])
def test_trigger_url(url):
    with pytest.raises(ValueError):t.trigger({'PHASE42_RENDER_URL':url,'PHASE42_RENDER_TOKEN':TOKEN},'deliver',forbidden)

def test_trigger():
    class Response:
        status=200
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,n):return b'{"status":"PREFLIGHT_PASS"}'
    def opener(req,timeout):
        assert req.full_url=='https://test.onrender.com/preflight' and req.get_method()=='POST' and req.get_header('Authorization')==HEADER
        return Response()
    assert t.trigger({'PHASE42_RENDER_URL':'https://test.onrender.com','PHASE42_RENDER_TOKEN':TOKEN},'preflight',opener)['http_status']==200

def test_real_delivery_role_restricted(monkeypatch):
    monkeypatch.setattr(w,'connection_parameters',lambda *a,**k:{'user':'neondb_owner'})
    status,result=w.dispatch('/deliver',HEADER,ENV,probe=lambda e:PASS,sender=forbidden)
    assert status==503 and result['status']=='DELIVERY_ROLE_REQUIRED'
