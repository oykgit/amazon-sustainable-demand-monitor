import unittest
import broad_discovery_plan as plan
from expanded_campaign_reporting import email_report,send_daily

def payload():
    return dict(day="2026-12-27",state="COMPLETE",requests=19,known_tokens=140,unresolved=0,
                screened=70,preliminary=7,seven_day_runs=1,seven_day_tokens=140,seven_day_unresolved=0,
                family_coverage=[dict(family=f.key,category_group=f.group,search_accepted=True,visible_screens=10,preliminary=1) for f in plan.families(1)])

class Ledger:
    def __init__(self):self.pending=True;self.accepted=None
    def email_claim(self):
        if not self.pending:return None
        self.pending=False;return payload()
    def email_settle(self,day,accepted):self.accepted=accepted;return True

class Reporting(unittest.TestCase):
    def test_family_reporting(self):
        subject,body=email_report(payload())
        self.assertIn("pet supply organiser: yes / 10 / 1",body)
        self.assertIn("Commercial verification: NOT ENABLED",body)
    def test_raw_rejected(self):
        p=payload();p["family_coverage"][0]["asin"]="B000000001"
        with self.assertRaises(ValueError):email_report(p)
    def test_overrun_reported(self):
        p=payload();p["known_tokens"]=151
        self.assertIn("attention required",email_report(p)[0])
    def test_bad_coverage(self):
        p=payload();p["family_coverage"][0]["family"]="unknown"
        with self.assertRaises(ValueError):email_report(p)
    def test_no_retry(self):
        l=Ledger()
        def sender(*a):raise TimeoutError()
        self.assertEqual(send_daily(l,sender,{}),"EMAIL_UNCONFIRMED_NO_RETRY")
        self.assertEqual(send_daily(l,sender,{}),"EMAIL_NOT_CLAIMED")
        self.assertFalse(l.accepted)

    def test_valid_rejection_audit(self):
        p=payload(); p["rejection_counts"]={"METADATA_HOLD":63,"PRELIMINARY_DEMAND_REVIEW":7}
        _,body=email_report(p)
        self.assertIn("Required catalogue metadata unavailable: 63",body)
        self.assertNotIn("Confirmed commercial opportunities: 0",body)
    def test_invalid_audit(self):
        for audit in ({"METADATA_HOLD":70},{"B000000001":63,"PRELIMINARY_DEMAND_REVIEW":7},
                      {"METADATA_HOLD":63,"PRELIMINARY_DEMAND_REVIEW":True}):
            p=payload();p["rejection_counts"]=audit
            with self.assertRaises(ValueError):email_report(p)

    def test_supplier_aggregate(self):
        p=payload();p["supplier_counts"]={"EXACT_GTIN_CATALOGUE_LEAD":3}
        self.assertIn("Exact catalogue leads; no verified cost: 3",email_report(p)[1])
        p["supplier_counts"]={"EXACT_GTIN_CATALOGUE_LEAD":8}
        with self.assertRaises(ValueError):email_report(p)

    def test_claim_wrapper_selection(self):
        from expanded_campaign_storage import Ledger
        from unittest.mock import patch
        for installed in (False,True):
            ledger=Ledger(None)
            with patch.object(ledger,"_call",side_effect=[False,installed,{"day":"2026-12-27"}]) as call:
                self.assertEqual(ledger.email_claim(),{"day":"2026-12-27"})
                self.assertEqual(call.call_count,3)
                self.assertEqual(call.call_args.args[0],"SELECT expanded_uk.email_claim_with_audit()" if installed else "SELECT expanded_uk.email_claim()")
        ledger=Ledger(None)
        with patch.object(ledger,"_call",side_effect=[True,TimeoutError()]) as call:
            with self.assertRaises(TimeoutError):ledger.email_claim()
            self.assertEqual(call.call_count,2)
