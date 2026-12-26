import unittest
from unittest.mock import patch
from datetime import datetime,timezone
import broad_discovery_plan as plan
import expanded_campaign_transport as t
import expanded_campaign_operations as ops

class Wiring(unittest.TestCase):
    def test_hard_disarmed(self):
        e={"EXPANDED_UK_DISCOVERY_ENABLED":"true","EXPANDED_UK_APPROVAL":ops.APPROVAL,
           "EXPANDED_UK_EMAIL_ENABLED":"true","EXPANDED_UK_RETENTION_ENABLED":"true"}
        with patch.object(ops,"connection",side_effect=AssertionError("no connection")):
            self.assertEqual(ops.run_live(e),"EXPANDED_LIVE_NOT_RELEASED")
            self.assertEqual(ops.purge(e),"EXPANDED_RETENTION_NOT_RELEASED")
            self.assertEqual(ops.run_email(e),"EXPANDED_EMAIL_NOT_RELEASED")
            self.assertIsNone(ops.dashboard({}))
    def test_allowlist(self):
        for day in range(1,8):
            for r in plan.search_plan(day):
                req=(r["endpoint"],r["params"])
                self.assertTrue(t.valid_plan(req,day))
                self.assertFalse(t.valid_plan(req,day%7+1))
        self.assertFalse(t.valid_plan(("/search",{"domain":1,"term":"anything"}),1))
        self.assertFalse(t.valid_plan(("/product",{"domain":2,"asin":"B000000001"}),1))
    def test_bad_request_no_connection(self):
        with patch.object(t.http.client,"HTTPSConnection") as conn:
            self.assertIsNone(t.exchange(("/unapproved",{}),"test_key_123456789",datetime(2099,1,1,tzinfo=timezone.utc),lambda:True,1))
            conn.assert_not_called()
    def test_gate_before_request(self):
        r=plan.search_plan(1)[0]
        with patch.object(t.http.client,"HTTPSConnection") as conn:
            self.assertIsNone(t.exchange((r["endpoint"],r["params"]),"test_key_123456789",datetime(2099,1,1,tzinfo=timezone.utc),lambda:False,1))
            conn.return_value.request.assert_not_called()
            conn.return_value.close.assert_called_once()
