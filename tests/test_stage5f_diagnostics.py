import gzip
import json
import unittest
from unittest.mock import patch
import stage5f_diagnostics as f

class OfflineDiagnostics(unittest.TestCase):
    def setUp(self):
        self.root,self.batch=f._fixture_bytes()
        self.good=f.SyntheticResponse(body=self.root)
        self.good_batch=f.SyntheticResponse(body=self.batch)
    def diagnose(self,**kwargs): return f.diagnose(f.SyntheticResponse(**kwargs),"root")
    def test_baseline(self):
        self.assertEqual(self.diagnose(body=self.root),"ENVELOPE_ACCEPTED")
    def test_gzip(self):
        self.assertEqual(self.diagnose(body=gzip.compress(self.root),encoding="gzip"),"ENVELOPE_ACCEPTED")
    def test_corrupt_gzip(self):
        self.assertEqual(self.diagnose(body=b"x",encoding="gzip"),"GZIP_DECODE_FAILURE")
    def test_unsupported_encoding(self):
        self.assertEqual(self.diagnose(body=self.root,encoding="zstd"),"UNSUPPORTED_ENCODING")
    def test_wire_limit(self):
        self.assertEqual(self.diagnose(body=b"x"*(f.MAX_WIRE+1)),"WIRE_LIMIT_OR_INVALID_TYPE")
    def test_zip_bomb(self):
        self.assertEqual(self.diagnose(body=gzip.compress(b"x"*(f.MAX_BODY+1)),encoding="gzip"),"DECOMPRESSED_BODY_LIMIT")
    def test_http_statuses(self):
        for status,reason in f.HTTP_CODES.items():
            with self.subTest(status=status): self.assertEqual(self.diagnose(status=status,body=b"PRIVATE"),reason)
    def test_non_success_not_parsed(self):
        self.assertEqual(self.diagnose(status=302,body=self.root),"HTTP_OTHER_NON_SUCCESS")
    def test_bool_http_status(self):
        self.assertEqual(self.diagnose(status=True,body=self.root),"INVALID_HTTP_STATUS")
    def test_bad_json(self):
        self.assertEqual(self.diagnose(body=b'PRIVATE'),"INVALID_JSON")
    def test_duplicate_keys(self):
        self.assertEqual(self.diagnose(body=b'{"tokensConsumed":1,"tokensConsumed":1}'),"DUPLICATE_JSON_KEY")
    def test_provider_error_not_leaked(self):
        doc=json.loads(self.root);doc["error"]={"message":"PRIVATE_KEY_MUST_NOT_LEAK"}
        self.assertEqual(self.diagnose(body=json.dumps(doc).encode()),"INVALID_RESPONSE")
    def test_unexpected_cost(self):
        doc=json.loads(self.root);doc["tokensConsumed"]=2
        self.assertEqual(self.diagnose(body=json.dumps(doc).encode()),"TOKEN_ACCOUNTING_UNEXPECTED")
    def test_negative_balance(self):
        doc=json.loads(self.root);doc["tokensLeft"]=-1
        self.assertEqual(self.diagnose(body=json.dumps(doc).encode()),"BALANCE_UNKNOWN_OR_NEGATIVE")
    def test_insufficient_balance(self):
        doc=json.loads(self.root);doc["tokensLeft"]=0
        self.assertEqual(self.diagnose(body=json.dumps(doc).encode()),"INSUFFICIENT_SECOND_REQUEST_BALANCE")
    def test_wrong_market(self):
        doc=json.loads(self.root);next(iter(doc["categories"].values()))["domainId"]=1
        self.assertEqual(self.diagnose(body=json.dumps(doc).encode()),"WRONG_MARKET")
    def test_root_name_changed(self):
        doc=json.loads(self.root);next(iter(doc["categories"].values()))["name"]="Different Root"
        self.assertEqual(self.diagnose(body=json.dumps(doc).encode()),"INVALID_ROOT_RESPONSE")
    def test_blank_placeholder(self):
        doc=json.loads(self.root);doc["categories"][str(f.BLANK_ID)]={"catId":f.BLANK_ID,"name":"?"}
        self.assertEqual(self.diagnose(body=json.dumps(doc).encode()),"BLANK_CATEGORY_PLACEHOLDER_REVIEW")
    def test_unknown_exception_not_leaked(self):
        with patch.object(f,"check_envelope",side_effect=RuntimeError("PRIVATE_SECRET")):
            self.assertEqual(self.diagnose(body=self.root),"UNKNOWN_VALIDATION_FAILURE")
    def test_unknown_transport_not_leaked(self):
        self.assertEqual(self.diagnose(transport_failure="PRIVATE_SECRET"),"TRANSPORT_UNCERTAIN")
    def test_root_failure_no_batch_or_replay(self):
        result=f.simulate(f.SyntheticResponse(status=402),self.good_batch)
        self.assertEqual(result["trace"],[{"step":"root","reason":"HTTP_ACCESS_NOT_GRANTED"}])
        self.assertEqual(result["replay_status"],"CLAIM_BLOCKED")
        self.assertEqual(result["replay_new_fetches"],0)
        self.assertFalse(result["private_evidence_created_in_memory"])
    def test_batch_failure_no_replay(self):
        result=f.simulate(self.good,f.SyntheticResponse(status=429))
        self.assertEqual([x["step"] for x in result["trace"]],["root","batch"])
        self.assertEqual(result["replay_new_fetches"],0)
        self.assertFalse(result["private_evidence_created_in_memory"])
    def test_success_only_simulated(self):
        result=f.simulate(self.good,self.good_batch)
        self.assertEqual(result["status"],"MOCK_PRIVATE_EVIDENCE_READY")
        self.assertEqual(result["provider_requests"],0)
        self.assertEqual(result["replay_new_fetches"],0)
    def test_invalid_kind(self):
        self.assertEqual(f.diagnose(self.good,"not-kind"),"INVALID_REQUEST_KIND")
    def test_no_network(self):
        with patch("socket.socket",side_effect=AssertionError("network forbidden")):
            r=f.report()
        self.assertEqual(r["provider_requests"],0)
        self.assertEqual(r["production_database_writes"],0)
        self.assertFalse(r["production_ready"])
        self.assertFalse(f.LIVE_RELEASED)
    def test_safe_report_shape(self):
        r=f.report(); raw=json.dumps(r)
        for text in ("tokensLeft","payload","PRIVATE_SECRET","YOUR_API_KEY","categoryParents"):
            self.assertNotIn(text,raw)
        self.assertEqual(r["original_failure_cause"],"UNDETERMINED")
        self.assertFalse(r["prior_attempt_reset"])
    def test_contract(self):
        r=f.report()["contract"]
        self.assertEqual(r["root_params"],{"domain":2,"category":"0","parents":0})
        self.assertEqual(r["batch_params"]["parents"],1)
        self.assertEqual(len(r["batch_params"]["category"].split(",")),5)
        self.assertEqual(r["documented_max_tokens"],2)
if __name__=="__main__": unittest.main()
