import gzip
import json
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
import stage5i_category_verification as g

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

class BatchVerificationTests(unittest.TestCase):
    def setUp(self):
        _,self.batch=g._fixture_bytes()
        self.deadline=datetime(2099,1,1,tzinfo=timezone.utc)
    def exchange(self,reply,allow=True):
        c=Connection(reply)
        def gate(): c.events.append("gate");return allow
        result=g.batch_exchange("FAKE_KEY_NOT_REAL_123456",self.deadline,gate,connection_factory=lambda *a,**k:c)
        return c,result
    def test_default_disarmed(self): self.assertEqual(g.run_live({}),"DISARMED")
    def test_legacy_enabled_blocks(self):
        self.assertEqual(g.run_live({"STAGE5I_BATCH_ENABLED":"true","STAGE5G_ROOT_ENABLED":"false","STAGE5I_APPROVAL":g.APPROVAL,"STAGE5E_CATEGORY_ENABLED":"true","STAGE5E_RETENTION_ENABLED":"true"}),"DISARMED")
    def test_no_credentials(self):
        self.assertEqual(g.run_live({"STAGE5I_BATCH_ENABLED":"true","STAGE5G_ROOT_ENABLED":"false","STAGE5I_APPROVAL":g.APPROVAL,"STAGE5E_CATEGORY_ENABLED":"false","STAGE5E_RETENTION_ENABLED":"true"}),"CREDENTIALS_NOT_CONFIGURED")
    def test_fixed_batch_and_gate(self):
        c,(r,reason)=self.exchange(Reply(200,self.batch))
        self.assertIsNone(reason)
        self.assertEqual(c.events,["connect","gate","request","close"])
        self.assertEqual(urlsplit(c.path).path,"/category")
        self.assertEqual(parse_qs(urlsplit(c.path).query),{"domain":["2"],"category":[",".join(str(x) for x in g.AUTHORIZED_IDS)],"parents":["1"],"key":["FAKE_KEY_NOT_REAL_123456"]})
        self.assertEqual(g.summarize(r),("BATCH_CHAIN_MATCH_REVIEW_ONLY",1))
    def test_gate_denied_no_send(self):
        c,(r,_)=self.exchange(Reply(200,self.batch),False)
        self.assertNotIn("request",c.events)
        self.assertEqual(g.summarize(r),("DISPATCH_BLOCKED",None))
    def test_gzip(self):
        _,(r,_)=self.exchange(Reply(200,gzip.compress(self.batch),"gzip"))
        self.assertEqual(g.summarize(r),("BATCH_CHAIN_MATCH_REVIEW_ONLY",1))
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
        doc=json.loads(self.batch);next(iter(doc["categories"].values()))["domainId"]=1
        self.assertEqual(g.summarize(g.SyntheticResponse(body=json.dumps(doc).encode())),("WRONG_MARKET",1))
    def test_no_cost_outside_bound(self):
        doc=json.loads(self.batch);doc["tokensConsumed"]=2
        self.assertEqual(g.summarize(g.SyntheticResponse(body=json.dumps(doc).encode())),("TOKEN_ACCOUNTING_UNEXPECTED",None))
    def test_transport_timeout_class(self):
        def factory(*args,**kwargs): raise TimeoutError("PRIVATE")
        r,_=g.batch_exchange("FAKE",self.deadline,lambda:True,connection_factory=factory)
        self.assertEqual(g.summarize(r),("CONNECT_TIMEOUT",None))
    def test_no_replay_after_failure(self):
        d=g.simulate(g.SyntheticResponse(status=429))
        self.assertEqual((d["state"],d["dispatches"],d["replay"]),("BLOCKED",1,"CLAIM_BLOCKED"))
    def test_no_replay_after_complete(self):
        d=g.simulate(g.SyntheticResponse(body=self.batch))
        self.assertEqual((d["state"],d["dispatches"],d["replay"]),("COMPLETE",1,"CLAIM_BLOCKED"))
    def test_uncertain_gate_no_retry(self):
        c=Connection(Reply(200,self.batch))
        def bad(): raise RuntimeError("SECRET")
        r,reason=g.batch_exchange("FAKE",self.deadline,bad,connection_factory=lambda *a,**k:c)
        self.assertEqual((r,reason),(None,"LEDGER_GATE_UNCONFIRMED"))
        self.assertNotIn("request",c.events)
    def test_settlement_failure(self):
        ledger=g.MockLedger()
        def fetch(d,gate): gate();return g.SyntheticResponse(body=self.batch),None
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
        path=Path(g.__file__).parent/"sql/stage5i_batch_verification.sql"
        match=re.search(r"reason text CHECK\(reason IN \(([^)]+)\)\)",path.read_text())
        self.assertEqual(set(re.findall(r"'([^']+)'",match.group(1))),g.REASONS)
    def modified(self, change):
        doc=json.loads(self.batch)
        change(doc)
        return g.summarize(g.SyntheticResponse(body=json.dumps(doc).encode()))
    def first(self, doc):
        return doc["categories"][str(g.AUTHORIZED_IDS[0])]
    def root(self, doc):
        return next(n for n in doc["categoryParents"].values() if n["parent"]==0)
    def test_missing_lead(self):
        self.assertEqual(self.modified(lambda d:d["categories"].pop(str(g.AUTHORIZED_IDS[0]))),("MISSING_REQUESTED_CATEGORY",1))
    def test_unexpected_lead(self):
        def change(d): d["categories"]["123"]=dict(self.first(d),catId=123)
        self.assertEqual(self.modified(change),("UNEXPECTED_CATEGORY",1))
    def test_overlapping_maps(self):
        def change(d): d["categoryParents"][str(g.AUTHORIZED_IDS[0])]=self.first(d)
        self.assertEqual(self.modified(change),("OVERLAPPING_CATEGORY_MAPS",1))
    def test_changed_label(self):
        self.assertEqual(self.modified(lambda d:self.first(d).update(name="OTHER")),("NODE_LABEL_MISMATCH",1))
    def test_wrong_parent(self):
        self.assertEqual(self.modified(lambda d:self.first(d).update(parent=0)),("NODE_PARENT_MISMATCH",1))
    def test_not_browse(self):
        self.assertEqual(self.modified(lambda d:self.first(d).update(isBrowseNode=False)),("NODE_NOT_BROWSE",1))
    def test_nonleaf(self):
        self.assertEqual(self.modified(lambda d:self.first(d).update(children=[123])),("NONLEAF_REVIEW_REQUIRED",1))
    def test_missing_ancestor(self):
        self.assertEqual(self.modified(lambda d:d["categoryParents"].pop(str(self.first(d)["parent"]))),("MISSING_ANCESTOR",1))
    def test_parent_label(self):
        self.assertEqual(self.modified(lambda d:d["categoryParents"][str(self.first(d)["parent"])].update(name="OTHER")),("PARENT_LABEL_MISMATCH",1))
    def test_parent_nonbrowse(self):
        self.assertEqual(self.modified(lambda d:d["categoryParents"][str(self.first(d)["parent"])].update(isBrowseNode=False)),("ANCESTOR_NOT_BROWSE",1))
    def test_root_name_changed(self):
        self.assertEqual(self.modified(lambda d:self.root(d).update(name="OTHER")),("ROOT_LABEL_MISMATCH",1))
    def test_missing_parent_link(self):
        self.assertEqual(self.modified(lambda d:self.root(d).update(children=[])),("PARENT_CHILD_LINK_MISMATCH",1))
    def test_cycle(self):
        def change(d):
            root=self.root(d); p=d["categoryParents"][str(self.first(d)["parent"])]
            root["parent"]=p["catId"]; p["children"].append(root["catId"])
        self.assertEqual(self.modified(change),("PARENT_CHAIN_CYCLE_OR_DEPTH",1))
    def test_extra_ancestor(self):
        def change(d): d["categoryParents"]["123"]=dict(self.root(d),catId=123)
        self.assertEqual(self.modified(change),("UNEXPECTED_ANCESTOR",1))
    def test_conflict_id_ancestor(self):
        def change(d):
            root=self.root(d); root_id=root["catId"]; root["catId"]=560800
            d["categoryParents"]["560800"]=d["categoryParents"].pop(str(root_id))
            for n in d["categoryParents"].values():
                if n["parent"]==root_id: n["parent"]=560800
        self.assertEqual(self.modified(change),("CONFLICTING_ANCESTOR",1))
    def test_zero_remaining_balance(self):
        self.assertEqual(self.modified(lambda d:d.update(tokensLeft=0)),("BATCH_CHAIN_MATCH_REVIEW_ONLY",1))
    def test_prior_flag_must_be_false(self):
        env={"STAGE5I_BATCH_ENABLED":"true","STAGE5I_APPROVAL":g.APPROVAL,"STAGE5G_ROOT_ENABLED":"true","STAGE5E_CATEGORY_ENABLED":"false","STAGE5E_RETENTION_ENABLED":"true"}
        self.assertEqual(g.run_live(env),"DISARMED")
    def test_contract_drift_no_send(self):
        with patch.object(g,"AUTHORIZED_IDS",(1,)):
            c,(r,_)=self.exchange(Reply(200,self.batch))
        self.assertNotIn("request",c.events)
        self.assertEqual(g.summarize(r),("DISPATCH_BLOCKED",None))
    def test_sensitive_data_never_returned(self):
        r=self.modified(lambda d:self.first(d).update(name="SECRET_PRIVATE_DATA"))
        self.assertNotIn("SECRET_PRIVATE_DATA",str(r))
    def test_no_independent_root_corroboration(self):
        self.assertFalse(g.report()["independent_root_corroboration"])
if __name__=="__main__": unittest.main()
