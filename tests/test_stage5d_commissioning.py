import gzip
import json
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock
import stage5d_commissioning as s

class CommissioningTests(unittest.TestCase):
    def setUp(self):
        self.ledger=s.MockLedger()
        self.fetch=s.mock_fetch()
    def run_mock(self,fetch=None):
        return s._run(self.ledger,fetch or self.fetch,simulated=True)
    def mutate(self,kind,fn):
        def fetch(k,d,c):
            raw=self.fetch(k,d,c)
            if k!=kind: return raw
            doc=json.loads(raw); fn(doc); return json.dumps(doc).encode()
        return fetch
    def test_exact_requests(self):
        self.assertEqual(s.params("root"),{"domain":2,"category":"0","parents":0})
        self.assertEqual(set(map(int,s.params("batch")["category"].split(","))),set(s.LEADS))
        self.assertEqual(s.params("batch")["parents"],1)
        with self.assertRaises(s.Blocked): s.params("finder")
    def test_two_calls(self):
        r=self.run_mock()
        self.assertEqual(r["status"],"MOCK_LOOKUPS_ACCOUNTED")
        self.assertEqual(r["known_actual_tokens"],2)
        self.assertEqual(r["simulated_attempts"],2)
        self.assertEqual(r["provider_attempts"],0)
        self.assertEqual(r["structural_match_count"],5)
    def test_no_registration(self):
        r=self.run_mock()
        self.assertEqual(r["verified_provider_category_ids"],[])
        self.assertEqual(r["approved_for_live_research"],[])
        self.assertFalse(r["commercial_research_enabled"])
        self.assertFalse(r["purchases_enabled"])
    def test_replay(self):
        self.run_mock()
        self.assertEqual(self.run_mock()["status"],"CLAIM_BLOCKED")
    def test_crash_claim(self):
        self.ledger.claim()
        self.assertEqual(self.run_mock()["simulated_attempts"],0)
    def test_root_overrun(self):
        r=self.run_mock(self.mutate("root",lambda d:d.update(tokensConsumed=2)))
        self.assertEqual(r["simulated_attempts"],1)
        self.assertEqual(self.ledger.state,"BLOCKED")
    def test_second_overrun(self):
        r=self.run_mock(self.mutate("batch",lambda d:d.update(tokensConsumed=2)))
        self.assertEqual(r["status"],"UNCERTAIN_OR_BLOCKED_NO_RETRY")
        self.assertEqual(self.run_mock()["simulated_attempts"],0)
    def test_root_balance(self):
        r=self.run_mock(self.mutate("root",lambda d:d.update(tokensLeft=0)))
        self.assertEqual(r["simulated_attempts"],1)
    def test_negative_balance(self):
        r=self.run_mock(self.mutate("root",lambda d:d.update(tokensLeft=-1)))
        self.assertEqual(r["simulated_attempts"],1)
    def test_missing_balance(self):
        self.assertEqual(self.run_mock(self.mutate("root",lambda d:d.pop("tokensLeft")))["simulated_attempts"],1)
    def test_bool_balance(self):
        self.assertEqual(self.run_mock(self.mutate("root",lambda d:d.update(tokensLeft=True)))["simulated_attempts"],1)
    def test_root_provider_error(self):
        self.assertEqual(self.run_mock(self.mutate("root",lambda d:d.update(error={"message":"secret"})))["simulated_attempts"],1)
    def test_bad_json(self):
        self.assertEqual(self.run_mock(lambda *a:b"{")["simulated_attempts"],1)
    def test_root_domain(self):
        def mutate(d): next(iter(d["categories"].values()))["domainId"]=1
        self.assertEqual(self.run_mock(self.mutate("root",mutate))["simulated_attempts"],1)
    def test_invalid_root(self):
        self.assertEqual(self.run_mock(self.mutate("root",lambda d:d.update(categories={})))["simulated_attempts"],1)
    def test_root_name_unexpected(self):
        def mutate(d): next(iter(d["categories"].values()))["name"]="Grocery"
        self.assertEqual(self.run_mock(self.mutate("root",mutate))["simulated_attempts"],1)
    def test_second_missing_nodes(self):
        r=self.run_mock(self.mutate("batch",lambda d:d.update(categories={})))
        self.assertEqual(r["status"],"MOCK_LOOKUPS_ACCOUNTED")
        self.assertFalse(r["mapping_structure_pass"])
    def test_fetch_timeout(self):
        def failure(*a): raise TimeoutError("do not disclose key")
        r=self.run_mock(failure)
        self.assertEqual(r["status"],"UNCERTAIN_OR_BLOCKED_NO_RETRY")
        self.assertNotIn("key",json.dumps(r))
    def test_claim_error(self):
        with patch.object(self.ledger,"claim",side_effect=RuntimeError()):
            self.assertEqual(self.run_mock()["status"],"LEDGER_UNAVAILABLE")
    def test_dispatch_revoked(self):
        with patch.object(self.ledger,"can_dispatch",return_value=False):
            self.assertEqual(self.run_mock()["simulated_attempts"],0)
    def test_root_settlement_failure(self):
        with patch.object(self.ledger,"root_ok",return_value=False):
            self.assertEqual(self.run_mock()["simulated_attempts"],1)
    def test_finish_failure(self):
        with patch.object(self.ledger,"finish",return_value=False):
            self.assertEqual(self.run_mock()["status"],"UNCERTAIN_OR_BLOCKED_NO_RETRY")
    def test_live_hard_gate(self):
        with patch.object(s,"_exchange") as exchange:
            r=s.run_live({"STAGE5D_LIVE_ENABLED":"true","STAGE5D_APPROVAL":s.APPROVAL,"STAGE5D_KEEPA_API_KEY":"x"*64})
            self.assertEqual(r["status"],"LIVE_RELEASE_BLOCKED"); exchange.assert_not_called()
    def test_release_requires_flag(self):
        with patch.object(s,"LIVE_RELEASED",True):
            self.assertEqual(s.run_live({})["status"],"NOT_AUTHORIZED")
    def test_release_requires_credentials(self):
        with patch.object(s,"LIVE_RELEASED",True):
            self.assertEqual(s.run_live({"STAGE5D_LIVE_ENABLED":"true","STAGE5D_APPROVAL":s.APPROVAL})["status"],"CREDENTIALS_NOT_CONFIGURED")
    def test_report_safety(self):
        r=s.report()
        self.assertFalse(r["live_released"])
        self.assertFalse(r["production_ready"])
        for k in ("provider_requests","paid_calls","production_database_writes"): self.assertEqual(r[k],0)
    def test_invalid_key(self):
        with patch.object(s.http.client,"HTTPSConnection") as conn:
            with self.assertRaises(s.Blocked): s._exchange("root","x",deadline=datetime.now(timezone.utc)+timedelta(minutes=1),dispatch_check=lambda:True)
            conn.assert_not_called()
    def mock_http(self,status=200,encoding="gzip",raw=b'{}',allowed=True):
        conn=MagicMock()
        response=conn.getresponse.return_value
        response.status=status; response.getheader.return_value=encoding
        response.read1.side_effect=[gzip.compress(raw) if encoding=="gzip" else raw,b""]
        with patch.object(s.http.client,"HTTPSConnection",return_value=conn) as cls:
            try: result=s._exchange("root","x"*64,deadline=datetime.now(timezone.utc)+timedelta(minutes=1),dispatch_check=lambda:allowed)
            except s.Blocked: result=None
            self.assertEqual(cls.call_args.args,("api.keepa.com",443))
        return conn,result
    def test_fixed_https_path(self):
        conn,r=self.mock_http()
        self.assertEqual(r,b'{}')
        self.assertEqual(conn.request.call_count,1)
        method,path=conn.request.call_args.args
        self.assertEqual(method,"GET")
        self.assertTrue(path.startswith("/category?domain=2&category=0&parents=0&key="))
    def test_redirect_not_followed(self):
        conn,r=self.mock_http(status=302)
        self.assertIsNone(r); self.assertEqual(conn.request.call_count,1)
    def test_429_no_retry(self):
        conn,r=self.mock_http(status=429)
        self.assertIsNone(r); self.assertEqual(conn.request.call_count,1)
    def test_tls_recheck(self):
        conn,r=self.mock_http(allowed=False)
        self.assertIsNone(r); conn.request.assert_not_called()
    def test_unsupported_encoding(self):
        conn,r=self.mock_http(encoding="br")
        self.assertIsNone(r); self.assertEqual(conn.request.call_count,1)
    def test_expired_before_connection(self):
        with patch.object(s.http.client,"HTTPSConnection") as conn:
            with self.assertRaises(s.Blocked): s._exchange("root","x"*64,deadline=datetime.now(timezone.utc)-timedelta(seconds=1),dispatch_check=lambda:True)
            conn.assert_not_called()

if __name__=="__main__": unittest.main()
