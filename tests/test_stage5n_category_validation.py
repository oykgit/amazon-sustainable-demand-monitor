import copy
import gzip
import json
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
import stage5n_category_validation as k

class Reply:
    def __init__(self,status,body,encoding="identity"):
        self.status=status;self.body=body;self.encoding=encoding;self.reads=0
    def getheader(self,k): return self.encoding
    def read1(self,n):
        self.reads+=1;out=self.body[:n];self.body=self.body[n:];return out
class Connection:
    def __init__(self,reply): self.reply=reply;self.events=[];self.path=None
    def connect(self):self.events.append("connect")
    def request(self,method,path,headers):self.events.append("request");self.path=path
    def getresponse(self):return self.reply
    def close(self):self.events.append("close")

class DiscoverySessionTests(unittest.TestCase):
    def setUp(self):
        self.search,self.lookup=k.fixtures()
        self.s={f:k.response(d) for f,d in self.search.items()}
        self.b=k.response(self.lookup)
        self.deadline=datetime(2099,1,1,tzinfo=timezone.utc)
    def execute(self,ledger=None,search=None,batch=None):
        trace=[];l=ledger or k.MockLedger();s=self.s if search is None else search
        def fake(plan,deadline,gate):
            if not gate():return None,"DISPATCH_BLOCKED"
            trace.append(plan)
            return (s[plan["family"]] if plan["endpoint"]=="/search" else self.b if batch is None else batch),None
        return k._execute(l,fake),l,trace
    def test_four_requests_and_dynamic_ids(self):
        code,l,trace=self.execute()
        self.assertEqual(code,k.SUCCESS)
        self.assertEqual(l.dispatched,4)
        self.assertEqual(l.costs,[1]*4)
        self.assertEqual(trace[:3],k.search_plan())
        self.assertEqual(trace[-1],k.lookup_plan(self.s))
    def test_partial_lookup(self):
        del self.lookup["categories"]["992111"]
        code,l,_=self.execute(batch=k.response(self.lookup))
        self.assertEqual(code,k.SUCCESS)
        self.assertEqual(sum(r["category_id"] is not None for r in l.rows),2)
    def test_private_minimization(self):
        _,l,_=self.execute()
        self.assertEqual(len(l.rows),3)
        for row in l.rows:self.assertEqual(set(row),{"family","result_code","category_id","parent_id"})
    def test_no_candidates_omit_batch(self):
        s={f:k.response({"tokensConsumed":1,"tokensLeft":90,"categories":{}}) for f in k.TERMS}
        code,l,t=self.execute(search=s)
        self.assertEqual(code,k.SUCCESS);self.assertEqual(len(t),3)
        self.assertTrue(all(r["category_id"] is None for r in l.rows))
    def test_search_http_failure_no_retry(self):
        self.s["drawer_organiser"]=k.SyntheticResponse(status=429)
        code,l,t=self.execute()
        self.assertEqual(l.state,"BLOCKED");self.assertEqual(len(t),2)
        self.assertEqual(l.costs,[1,None]);self.assertIsNone(l.rows)
        self.assertEqual(self.execute(ledger=l)[0],"CLAIM_BLOCKED")
    def test_malformed_after_send(self):
        self.s["cleaning_brush"]=k.SyntheticResponse(body=b'INVALID')
        _,l,t=self.execute();self.assertEqual(len(t),1);self.assertEqual(l.costs,[None])
    def test_wrong_market_known_cost(self):
        next(iter(self.search["cleaning_brush"]["categories"].values()))["domainId"]=1
        self.s["cleaning_brush"]=k.response(self.search["cleaning_brush"])
        _,l,t=self.execute();self.assertEqual(len(t),1);self.assertEqual(l.costs,[1])
    def test_insufficient_balance_halts(self):
        self.search["cleaning_brush"]["tokensLeft"]=0
        self.s["cleaning_brush"]=k.response(self.search["cleaning_brush"])
        _,l,t=self.execute();self.assertEqual(len(t),1);self.assertEqual(l.state,"BLOCKED")
    def test_unknown_or_excess_cost_halts(self):
        self.search["cleaning_brush"]["tokensConsumed"]=2
        self.s["cleaning_brush"]=k.response(self.search["cleaning_brush"])
        _,l,t=self.execute();self.assertEqual(len(t),1);self.assertEqual(l.costs,[None])
    def test_unexpected_lookup_id_holds_all(self):
        n=dict(next(iter(self.lookup["categories"].values())),catId=888)
        self.lookup["categories"]["888"]=n
        _,l,t=self.execute(batch=k.response(self.lookup))
        self.assertEqual(len(t),4);self.assertEqual(l.state,"BLOCKED");self.assertIsNone(l.rows)
    def test_settlement_failure_blocks(self):
        l=k.MockLedger()
        with patch.object(l,"settle",return_value=False):
            _,l,t=self.execute(ledger=l)
        self.assertEqual(len(t),1);self.assertEqual(l.state,"BLOCKED")
    def test_claim_uncertainty(self):
        l=k.MockLedger()
        with patch.object(l,"claim",side_effect=RuntimeError("secret")):
            code,_,t=self.execute(ledger=l)
        self.assertEqual(code,"CLAIM_UNCONFIRMED_NO_RETRY");self.assertEqual(t,[])
    def test_dispatch_gate_denies(self):
        l=k.MockLedger()
        with patch.object(l,"authorize_send",return_value=False):
            _,l,t=self.execute(ledger=l)
        self.assertEqual(t,[]);self.assertEqual(l.state,"BLOCKED")
    def test_finalization_failure_no_replay(self):
        l=k.MockLedger()
        with patch.object(l,"finish",return_value=False):
            _,l,t=self.execute(ledger=l)
        self.assertEqual(len(t),4);self.assertEqual(l.state,"BLOCKED")
        self.assertEqual(self.execute(ledger=l)[0],"CLAIM_BLOCKED")
    def test_success_no_replay(self):
        _,l,_=self.execute();self.assertEqual(self.execute(ledger=l)[0],"CLAIM_BLOCKED")
    def test_default_disarmed(self):self.assertEqual(k.run_live({}),"DISARMED")
    def test_prior_flag_must_be_disabled(self):
        e=dict(k.REQUIRED,STAGE5I_BATCH_ENABLED="true")
        self.assertEqual(k.run_live(e),"DISARMED")
        e["STAGE5I_BATCH_ENABLED"]="false";self.assertEqual(k.run_live(e),"CREDENTIALS_NOT_CONFIGURED")
    def test_plan_rejects_bad_endpoints_and_ids(self):
        for p in ({"endpoint":"/product","params":{}},
                  {"endpoint":"/category","params":{"domain":2,"category":"0","parents":1}},
                  {"endpoint":"/category","params":{"domain":2,"category":"1,1","parents":1}},
                  {"endpoint":"/category","params":{"domain":1,"category":"1","parents":1}},
                  {"endpoint":"/category","params":{"domain":2,"category":",".join(map(str,range(1,12))),"parents":1}}):
            self.assertFalse(k.valid_plan(p))
    def exchange(self,plan,reply,allow=True):
        c=Connection(reply)
        def gate():c.events.append("gate");return allow
        r=k.exchange(plan,"FAKE_KEY_123456789",self.deadline,gate,connection_factory=lambda *a,**kw:c)
        return c,r
    def test_search_wire_contract(self):
        c,(r,reason)=self.exchange(k.search_plan()[0],Reply(200,self.s["cleaning_brush"].body))
        self.assertIsNone(reason)
        self.assertEqual(c.events,["connect","gate","request","close"])
        self.assertEqual(urlsplit(c.path).path,"/search")
        q=parse_qs(urlsplit(c.path).query);self.assertEqual(q["type"],["category"]);self.assertEqual(q["domain"],["2"])
    def test_batch_wire_contract(self):
        c,_=self.exchange(k.lookup_plan(self.s),Reply(200,self.b.body))
        self.assertEqual(urlsplit(c.path).path,"/category")
        self.assertEqual(parse_qs(urlsplit(c.path).query)["category"],["992110,992111,992112,992120,992121,992122,992130,992131,992132"])
    def test_gate_before_send(self):
        c,_=self.exchange(k.search_plan()[0],Reply(200,b""),False)
        self.assertNotIn("request",c.events)
    def test_redirect_no_follow(self):
        reply=Reply(302,b"secret")
        c,_=self.exchange(k.search_plan()[0],reply)
        self.assertEqual(reply.reads,0);self.assertEqual(c.events.count("request"),1)
    def test_gzip(self):
        _,(r,_)=self.exchange(k.lookup_plan(self.s),Reply(200,gzip.compress(self.b.body),"gzip"))
        self.assertEqual(k.known_cost(r),1)
    def test_default_purge_disarmed(self):self.assertEqual(k.purge({}),"DISARMED")
    def test_offline_report_no_network(self):
        with patch("socket.socket",side_effect=AssertionError("network forbidden")):r=k.report()
        self.assertEqual(r["provider_requests"],0);self.assertEqual(r["paid_calls"],0);self.assertEqual(r["production_database_writes"],0)
        self.assertFalse(r["production_ready"])
        text=json.dumps(r)
        for val in ("992110","category_id","parent_id","tokensLeft"):self.assertNotIn(val,text)
    def test_all_live_flags_required(self):
        for flag in k.REQUIRED:
            env=dict(k.REQUIRED);env.pop(flag)
            self.assertEqual(k.run_live(env),"DISARMED",flag)
    def test_old_approval_rejected(self):
        env=dict(k.REQUIRED,STAGE5N_APPROVAL="AUTHORIZE_ONE_STAGE5L_UP_TO_SIX_KEEPA_REQUESTS")
        self.assertEqual(k.run_live(env),"DISARMED")
    def test_unapproved_endpoints_and_old_search_terms(self):
        import stage5k_live_discovery as old
        self.assertFalse(k.valid_plan(old.search_plan()[0]))
        self.assertFalse(k.valid_plan(old.search_plan()[2]))
        self.assertFalse(k.valid_plan({"endpoint":"/category","params":{"domain":2,"category":"560800","parents":1}}))
    def test_only_three_families_written(self):
        code,l,_=self.execute()
        self.assertEqual(code,k.SUCCESS)
        self.assertEqual({r["family"] for r in l.rows},set(k.TERMS))
    def test_unexpected_old_fifth_dispatch_denied(self):
        _,l,_=self.execute()
        self.assertFalse(l.authorize_send(5))
if __name__=="__main__":unittest.main()
