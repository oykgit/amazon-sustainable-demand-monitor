import gzip
import json
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
import stage5g_recovery as g

class Reply:
    def __init__(self,status,body,encoding="identity"):
        self.status=status;self.body=body;self.encoding=encoding;self.reads=0
    def getheader(self,k): return self.encoding
    def read1(self,n):
        self.reads+=1; out=self.body[:n];self.body=self.body[n:];return out
class Connection:
    def __init__(self,reply):
        self.reply=reply;self.events=[];self.path=None
    def connect(self): self.events.append("connect")
    def request(self,method,path,headers):
        self.events.append("request");self.path=path
        assert method=="GET" and headers["Accept-Encoding"]=="gzip"
    def getresponse(self): return self.reply
    def close(self): self.events.append("close")

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.root,_=g._fixture_bytes()
        self.deadline=datetime(2099,1,1,tzinfo=timezone.utc)
    def exchange(self,reply,allow=True):
        c=Connection(reply)
        def gate(): c.events.append("gate");return allow
        result=g.root_exchange("FAKE_KEY_NOT_REAL_123456",self.deadline,gate,connection_factory=lambda *a,**k:c)
        return c,result
    def test_default_disarmed(self): self.assertEqual(g.run_live({}),"DISARMED")
    def test_legacy_enabled_blocks(self):
        self.assertEqual(g.run_live({"STAGE5G_ROOT_ENABLED":"true","STAGE5G_APPROVAL":g.APPROVAL,"STAGE5E_CATEGORY_ENABLED":"true","STAGE5E_RETENTION_ENABLED":"true"}),"DISARMED")
    def test_no_credentials(self):
        self.assertEqual(g.run_live({"STAGE5G_ROOT_ENABLED":"true","STAGE5G_APPROVAL":g.APPROVAL,"STAGE5E_CATEGORY_ENABLED":"false","STAGE5E_RETENTION_ENABLED":"true"}),"CREDENTIALS_NOT_CONFIGURED")
    def test_fixed_root_and_gate(self):
        c,(r,reason)=self.exchange(Reply(200,self.root))
        self.assertIsNone(reason)
        self.assertEqual(c.events,["connect","gate","request","close"])
        self.assertEqual(urlsplit(c.path).path,"/category")
        self.assertEqual(parse_qs(urlsplit(c.path).query),{"domain":["2"],"category":["0"],"parents":["0"],"key":["FAKE_KEY_NOT_REAL_123456"]})
        self.assertEqual(g.summarize(r),("ENVELOPE_ACCEPTED",1))
    def test_gate_denied_no_send(self):
        c,(r,_)=self.exchange(Reply(200,self.root),False)
        self.assertNotIn("request",c.events)
        self.assertEqual(g.summarize(r),("DISPATCH_BLOCKED",None))
    def test_gzip(self):
        _,(r,_)=self.exchange(Reply(200,gzip.compress(self.root),"gzip"))
        self.assertEqual(g.summarize(r),("ENVELOPE_ACCEPTED",1))
    def test_http_error_no_body_read(self):
        reply=Reply(402,b"SECRET_ERROR")
        c,(r,_)=self.exchange(reply)
        self.assertEqual(reply.reads,0)
        self.assertEqual(g.summarize(r),("HTTP_ACCESS_NOT_GRANTED",None))
        self.assertEqual(c.events.count("request"),1)
    def test_redirect_never_followed(self):
        c,(r,_)=self.exchange(Reply(302,b""))
        self.assertEqual(c.events.count("request"),1)
        self.assertEqual(g.summarize(r),("HTTP_OTHER_NON_SUCCESS",None))
    def test_unknown_cost_on_invalid_json(self):
        self.assertEqual(g.summarize(g.SyntheticResponse(body=b'no')) ,("INVALID_JSON",None))
    def test_cost_from_valid_envelope_invalid_category(self):
        doc=json.loads(self.root);next(iter(doc["categories"].values()))["domainId"]=1
        self.assertEqual(g.summarize(g.SyntheticResponse(body=json.dumps(doc).encode())),("WRONG_MARKET",1))
    def test_no_cost_outside_bound(self):
        doc=json.loads(self.root);doc["tokensConsumed"]=2
        self.assertEqual(g.summarize(g.SyntheticResponse(body=json.dumps(doc).encode())),("TOKEN_ACCOUNTING_UNEXPECTED",None))
    def test_transport_timeout_class(self):
        def factory(*args,**kwargs): raise TimeoutError("PRIVATE")
        r,_=g.root_exchange("FAKE",self.deadline,lambda:True,connection_factory=factory)
        self.assertEqual(g.summarize(r),("CONNECT_TIMEOUT",None))
    def test_no_replay_after_failure(self):
        d=g.simulate(g.SyntheticResponse(status=429))
        self.assertEqual((d["state"],d["dispatches"],d["replay"]),("BLOCKED",1,"CLAIM_BLOCKED"))
    def test_no_replay_after_complete(self):
        d=g.simulate(g.SyntheticResponse(body=self.root))
        self.assertEqual((d["state"],d["dispatches"],d["replay"]),("COMPLETE",1,"CLAIM_BLOCKED"))
    def test_uncertain_gate_no_retry(self):
        c=Connection(Reply(200,self.root))
        def bad(): raise RuntimeError("SECRET")
        r,reason=g.root_exchange("FAKE",self.deadline,bad,connection_factory=lambda *a,**k:c)
        self.assertEqual((r,reason),(None,"LEDGER_GATE_UNCONFIRMED"))
        self.assertNotIn("request",c.events)
    def test_settlement_failure(self):
        ledger=g.MockLedger()
        def fetch(d,gate): gate();return g.SyntheticResponse(body=self.root),None
        with patch.object(ledger,"finish",return_value=False):
            self.assertEqual(g._execute(ledger,fetch),"SETTLEMENT_UNCONFIRMED_NO_RETRY")
        self.assertEqual(g._execute(ledger,fetch),"CLAIM_BLOCKED")
    def test_no_network_report(self):
        with patch("socket.socket",side_effect=AssertionError("network forbidden")):
            r=g.report()
        self.assertEqual(r["provider_requests"],0)
        self.assertEqual(r["production_database_writes"],0)
        self.assertFalse(r["production_ready"])
    def test_safe_report(self):
        r=json.dumps(g.report())
        for s in ("tokensLeft","categories","FAKE_KEY","PRIVATE","payload"):
            self.assertNotIn(s,r)
    def test_reason_whitelist_matches_migration(self):
        from pathlib import Path
        import re
        path=Path(g.__file__).parent/"sql/stage5g_root_recovery.sql"
        match=re.search(r"reason text CHECK\(reason IN \(([^)]+)\)\)",path.read_text())
        self.assertEqual(set(re.findall(r"'([^']+)'",match.group(1))),g.REASONS)
if __name__=="__main__": unittest.main()
