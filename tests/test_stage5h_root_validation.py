import copy
import tempfile
from pathlib import Path
import gzip
import itertools
import json
import unittest
from unittest.mock import patch
from stage5f_diagnostics import SyntheticResponse, _fixture_bytes
from stage5h_root_validation import assess, report, sample_cases, main

class RootValidationTests(unittest.TestCase):
    def setUp(self):
        raw, _ = _fixture_bytes()
        self.base = json.loads(raw)
    def value(self, **changes):
        d = copy.deepcopy(self.base)
        next(iter(d["categories"].values())).update(changes)
        return d
    def check(self, doc):
        return assess(SyntheticResponse(body=json.dumps(doc).encode()))
    def test_baseline(self):
        r = self.check(self.base)
        self.assertEqual(r["structure"], "ROOT_LIST_STRUCTURALLY_VALID")
        self.assertEqual(r["target"], "EXPECTED_ROOT_BROWSE_PRESENT")
        self.assertTrue(r["legacy_two_request_gate_passed"])
    def test_empty(self):
        r = self.check({**self.base, "categories":{}})
        self.assertEqual(r["findings"], ["ROOT_LIST_EMPTY"])
        self.assertEqual(r["target"], "NOT_ESTABLISHED")
    def test_nonroot_cannot_match(self):
        r = self.check(self.value(parent=55))
        self.assertEqual(r["findings"], ["NON_ROOT_NODE_PRESENT","EXPECTED_ROOT_NAME_ABSENT"])
        self.assertEqual(r["root_diagnostic"],"HOLD")
    def test_name_absent(self):
        self.assertEqual(self.check(self.value(name="Unknown"))["findings"], ["EXPECTED_ROOT_NAME_ABSENT"])
    def test_name_exact(self):
        self.assertEqual(self.check(self.value(name="home & kitchen"))["target"],"EXPECTED_ROOT_NAME_ABSENT")
    def test_alternate_exact_label(self):
        self.assertTrue(self.check(self.value(name="Kitchen & Home"))["legacy_two_request_gate_passed"])
    def test_name_not_browse(self):
        self.assertEqual(self.check(self.value(isBrowseNode=False))["findings"],["EXPECTED_ROOT_NOT_BROWSE"])
    def test_mixed_list_rejected(self):
        d = self.value()
        node = dict(next(iter(d["categories"].values())),catId=888,parent=99,name="Other")
        d["categories"]["888"]=node
        r = self.check(d)
        self.assertEqual(r["target"],"EXPECTED_ROOT_BROWSE_PRESENT")
        self.assertEqual(r["structure"],"NON_ROOT_NODE_PRESENT")
        self.assertEqual(r["root_diagnostic"],"HOLD")
    def test_unrelated_meta_category_allowed(self):
        d = self.value()
        node = dict(next(iter(d["categories"].values())),catId=888,name="Other",isBrowseNode=False)
        d["categories"]["888"]=node
        self.assertTrue(self.check(d)["legacy_two_request_gate_passed"])
    def test_zero_balance_root_only(self):
        r = self.check({**self.base,"tokensLeft":0})
        self.assertFalse(r["legacy_two_request_gate_passed"])
        self.assertEqual(r["root_diagnostic"],"ROOT_CONTRACT_AND_TARGET_MATCH_REVIEW_ONLY")
        self.assertIn("NO_BALANCE_FOR_FOLLOWUP",r["findings"])
    def test_bad_balance(self):
        for v in (-1,True,None,"100"):
            with self.subTest(v=v):
                self.assertEqual(self.check({**self.base,"tokensLeft":v})["legacy_reason"],"BALANCE_UNKNOWN_OR_NEGATIVE")
    def test_wrong_market(self):
        self.assertEqual(self.check(self.value(domainId=1))["legacy_reason"],"WRONG_MARKET")
    def test_bad_browse_type(self):
        self.assertEqual(self.check(self.value(isBrowseNode=1))["legacy_reason"],"INVALID_BROWSE_FLAG")
    def test_invalid_parent(self):
        self.assertEqual(self.check(self.value(parent=-1))["legacy_reason"],"INVALID_PARENT")
    def test_invalid_identity(self):
        self.assertEqual(self.check(self.value(catId=123))["legacy_reason"],"INVALID_CATEGORY_IDENTITY")
    def test_bad_children(self):
        self.assertEqual(self.check(self.value(children=[1,1]))["legacy_reason"],"INVALID_CHILDREN")
    def test_blank_placeholder(self):
        ident=2**63-1
        node=dict(next(iter(self.base["categories"].values())),catId=ident,name="?")
        self.assertEqual(self.check({**self.base,"categories":{str(ident):node}})["legacy_reason"],"BLANK_CATEGORY_PLACEHOLDER_REVIEW")
    def test_bad_cost(self):
        self.assertEqual(self.check({**self.base,"tokensConsumed":2})["legacy_reason"],"TOKEN_ACCOUNTING_UNEXPECTED")
    def test_http_and_transport(self):
        for inp,expected in [(SyntheticResponse(status=403),"HTTP_FORBIDDEN"),(SyntheticResponse(transport_failure="READ_TIMEOUT"),"READ_TIMEOUT")]:
            r=assess(inp)
            self.assertEqual(r["legacy_reason"],expected)
            self.assertEqual(r["root_diagnostic"],"HOLD")
    def test_duplicate_key(self):
        self.assertEqual(assess(SyntheticResponse(body=b'{"tokensConsumed":1,"tokensConsumed":0}'))["legacy_reason"],"DUPLICATE_JSON_KEY")
    def test_gzip(self):
        raw=json.dumps(self.base).encode()
        self.assertEqual(assess(SyntheticResponse(body=gzip.compress(raw),encoding="gzip")),self.check(self.base))
    def test_invalid_input(self):
        self.assertEqual(assess(None)["legacy_reason"],"INVALID_SYNTHETIC_INPUT")
    def test_no_sensitive_output(self):
        d=self.value(name="SENSITIVE_MARKER",websiteDisplayGroup="SECRET_BODY")
        r=json.dumps(self.check(d))
        self.assertNotIn("SENSITIVE_MARKER",r)
        self.assertNotIn("SECRET_BODY",r)
        self.assertNotIn("999991",r)
        self.assertNotIn("tokensLeft",r)
    def test_parity_matrix(self):
        for parent,name,browse,balance in itertools.product((0,5),("Home & Kitchen","Kitchen & Home","Other"),(True,False),(0,1)):
            with self.subTest(parent=parent,name=name,browse=browse,balance=balance):
                r=self.check({**self.value(parent=parent,name=name,isBrowseNode=browse),"tokensLeft":balance})
                expected=parent==0 and name!="Other" and browse and balance>0
                self.assertEqual(r["legacy_two_request_gate_passed"],expected)
                self.assertNotIn("INTERNAL_REVIEW_REQUIRED",r["findings"])
                self.assertFalse(r["registry_approved"])
    def test_disagreement_fails_closed(self):
        with patch("stage5h_root_validation.diagnose",return_value="ENVELOPE_ACCEPTED"):
            r=self.check(self.value(parent=85))
        self.assertEqual(r["findings"],["INTERNAL_REVIEW_REQUIRED"])
        self.assertFalse(r["legacy_two_request_gate_passed"])
        self.assertEqual(r["root_diagnostic"],"HOLD")
    def test_report_contains_no_live_release(self):
        r=report()
        self.assertEqual(r["evidence_kind"],"SYNTHETIC_ONLY")
        for field in ("provider_requests","paid_calls","production_database_writes"):
            self.assertEqual(r[field],0)
        for field in ("prior_attempt_reset","production_ready","live_enabled","category_registration_enabled","commercial_research_enabled","purchases_enabled"):
            self.assertIs(r[field],False)
        self.assertEqual(r["previous_failure_cause"],"UNDETERMINED_NO_RAW_RESPONSE_RETAINED")
    def test_cli_no_live_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            with self.assertRaises(SystemExit) as cm:
                with patch("sys.argv",["stage5h_root_validation.py","--output",str(output),"--mode","live"]):
                    main()
            self.assertEqual(cm.exception.code,2)
            self.assertFalse(output.exists())

if __name__=="__main__":
    unittest.main()
