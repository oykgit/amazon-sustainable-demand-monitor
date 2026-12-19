import json
import sys
import types
import unittest
from unittest.mock import patch
import stage5l_evidence_settlement as l
import stage5k_live_discovery as k

class RecoveryTests(unittest.TestCase):
    def env(self):
        return dict(l.REQUIRED,STAGE5D_KEEPA_API_KEY="FAKE_KEY_123456789",STAGE5D_LEDGER_URL="fake")
    def test_default_disarmed(self):
        self.assertEqual(l.run_live({}),"DISARMED")
        self.assertEqual(l.purge({}),"DISARMED")
    def test_each_gate_required(self):
        for name in l.REQUIRED:
            env=self.env();del env[name]
            with self.subTest(name=name):self.assertEqual(l.run_live(env),"DISARMED")
    def test_old_approval_rejected(self):
        env=self.env();env["STAGE5L_APPROVAL"]=k.APPROVAL
        self.assertEqual(l.run_live(env),"DISARMED")
    def test_old_stage_enabled_rejected(self):
        env=self.env();env["STAGE5K_DISCOVERY_ENABLED"]="true"
        self.assertEqual(l.run_live(env),"DISARMED")
    def test_no_credentials(self):
        env=self.env();del env["STAGE5D_LEDGER_URL"]
        self.assertEqual(l.run_live(env),"CREDENTIALS_NOT_CONFIGURED")
    def test_full_mocked_session_not_replayable(self):
        ledger=k.MockLedger();traces=[];s,b=k.fixtures()
        def fake(plan,key,deadline,gate):
            if not gate():return None,"BLOCKED"
            traces.append(plan)
            return k.response(s[plan["family"]] if plan["endpoint"]=="/search" else b),None
        mod=types.SimpleNamespace(_connect=lambda *_:None)
        with patch.dict(sys.modules,{"stage4_service":mod}),patch.object(l,"RecoveryLedger",return_value=ledger),patch.object(k,"exchange",side_effect=fake):
            self.assertEqual(l.run_live(self.env()),l.SUCCESS)
            self.assertEqual(l.run_live(self.env()),"CLAIM_BLOCKED")
        self.assertEqual(len(traces),6);self.assertEqual(ledger.costs,[1]*6)
    def test_claim_block_no_calls(self):
        ledger=k.MockLedger();ledger.state="DISARMED"
        mod=types.SimpleNamespace(_connect=lambda *_:None)
        with patch.dict(sys.modules,{"stage4_service":mod}),patch.object(l,"RecoveryLedger",return_value=ledger),patch.object(k,"exchange") as send:
            self.assertEqual(l.run_live(self.env()),"CLAIM_BLOCKED")
            send.assert_not_called()
    def test_ledger_named_functions_only(self):
        ledger=l.RecoveryLedger(lambda:None)
        with patch.object(ledger,"_call",return_value=True) as call:
            ledger.claim();ledger.authorize_send(1);ledger.settle(1,1,True,"ENVELOPE_ACCEPTED");ledger.finish([]);ledger.block();ledger.purge()
        for args in call.call_args_list:self.assertIn("SELECT stage5l.",args.args[0])
    def test_offline_report_redacted(self):
        with patch("socket.socket",side_effect=AssertionError("network forbidden")):report=l.report()
        self.assertEqual(report["provider_requests"],0)
        self.assertFalse(report["production_ready"])
        self.assertFalse(report["prior_ledger_reset"])
        for word in ("category_id","parent_id","tokensLeft","999101"):self.assertNotIn(word,json.dumps(report))

if __name__=="__main__":unittest.main()
