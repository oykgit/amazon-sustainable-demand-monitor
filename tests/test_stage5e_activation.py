import json
import unittest
from unittest.mock import patch
import stage5e_activation as a

class ActivationTests(unittest.TestCase):
    def setUp(self): self.ledger=a.MockLedger(); self.fetch=a.mock_fetch()
    def run_mock(self,fetch=None): return a._run(self.ledger,fetch or self.fetch,simulated=True)
    def test_default_disarmed(self): self.assertEqual(a.run_live({})["status"],"DISARMED")
    def test_approval_missing(self): self.assertEqual(a.run_live({"STAGE5E_CATEGORY_ENABLED":"true","STAGE5E_RETENTION_ENABLED":"true"})["status"],"DISARMED")
    def test_retention_missing(self): self.assertEqual(a.run_live({"STAGE5E_CATEGORY_ENABLED":"true","STAGE5E_APPROVAL":a.APPROVAL})["status"],"DISARMED")
    def test_category_disabled(self): self.assertEqual(a.run_live({"STAGE5E_RETENTION_ENABLED":"true","STAGE5E_APPROVAL":a.APPROVAL})["status"],"DISARMED")
    def test_credential_missing(self):
        env={"STAGE5E_CATEGORY_ENABLED":"true","STAGE5E_RETENTION_ENABLED":"true","STAGE5E_APPROVAL":a.APPROVAL}
        self.assertEqual(a.run_live(env)["status"],"CREDENTIALS_NOT_CONFIGURED")
    def test_mock_evidence(self):
        r=self.run_mock()
        self.assertEqual(r["status"],"MOCK_PRIVATE_EVIDENCE_READY")
        self.assertEqual(r["simulated_attempts"],2)
        self.assertEqual(r["provider_attempts"],0)
        self.assertEqual(len(self.ledger.evidence["matches"]),5)
        self.assertEqual(self.ledger.evidence["mode"],"PRIVATE_CATEGORY_VERIFICATION_SIMULATED")
    def test_minimized_fields(self):
        self.run_mock()
        for row in self.ledger.evidence["matches"]:
            self.assertEqual(set(row),{"category_id","family","root_id","path","status"})
        self.assertNotIn("tokensLeft",json.dumps(self.ledger.evidence))
    def test_never_approved(self):
        self.assertFalse(self.run_mock()["registry_approved"])
        self.assertFalse(self.ledger.evidence["registry_approved"])
    def test_no_replay(self):
        self.run_mock()
        self.assertEqual(self.run_mock()["status"],"CLAIM_BLOCKED")
    def test_failed_transport(self):
        def bad(*args): raise TimeoutError("do not publish")
        self.assertEqual(self.run_mock(bad)["status"],"UNCERTAIN_OR_BLOCKED_NO_RETRY")
        self.assertIsNone(self.ledger.evidence)
        self.assertEqual(self.run_mock()["status"],"CLAIM_BLOCKED")
    def test_failed_private_storage(self):
        with patch.object(self.ledger,"finish_with_evidence",return_value=False):
            self.assertEqual(self.run_mock()["status"],"UNCERTAIN_OR_BLOCKED_NO_RETRY")
        self.assertEqual(self.run_mock()["status"],"CLAIM_BLOCKED")
    def test_dispatch_revoked(self):
        with patch.object(self.ledger,"can_dispatch",return_value=False):
            self.assertEqual(self.run_mock()["simulated_attempts"],0)
    def test_purge_disarmed(self): self.assertEqual(a.purge({}),"DISARMED")
    def test_purge_no_credentials(self): self.assertEqual(a.purge({"STAGE5E_RETENTION_ENABLED":"true"}),"LEDGER_NOT_CONFIGURED")
    def test_report_safety(self):
        r=a.report()
        self.assertEqual(r["paid_calls"],0); self.assertEqual(r["provider_requests"],0)
        self.assertFalse(r["production_ready"])

if __name__=="__main__": unittest.main()
