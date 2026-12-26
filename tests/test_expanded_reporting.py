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
        self.assertIn("Confirmed commercial opportunities: 0",body)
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
