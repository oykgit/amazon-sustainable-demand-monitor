import copy
from datetime import date
import unittest
from stage5p_operations import *
import test_stage5o_product_discovery as fixture

class Fake(fixture.Fake):
    day=date(2026,12,20)
class Email:
    def __init__(self):self.state="PENDING"
    def email_claim(self):
        if self.state!="PENDING":return None
        self.state="CLAIMED"
        return dict(day="2026-12-20",state="COMPLETE",requests=4,known_tokens=36,unresolved=0,screened=6,preliminary=1,seven_day_runs=1,seven_day_tokens=36,seven_day_unresolved=0)
    def email_settle(self,day,accepted):
        self.state="ACCEPTED" if accepted else "UNCONFIRMED";return True

class Stage5P(unittest.TestCase):
    def simulate(self,data):
        l=Fake();it=iter(data)
        def fetch(p,d,g):
            self.assertTrue(prior.valid_plan(p));self.assertTrue(g());return next(it)
        return execute(l,fetch,fixture.NOW),l,fetch
    def test_paid_budget(self):
        status,l,fetch=self.simulate(fixture.fixture())
        self.assertEqual(status,SUCCESS);self.assertEqual(l.calls,[10,10,10,6]);self.assertEqual(len(l.rows),6)
        self.assertEqual(execute(l,fetch,fixture.NOW),"CLAIM_BLOCKED")
    def test_no_candidates(self):
        status,l,_=self.simulate(fixture.fixture(True))
        self.assertEqual(status,SUCCESS);self.assertEqual(l.calls,[10]*3);self.assertEqual(l.rows,[])
    def test_unknown_stops(self):
        d=fixture.fixture();d[1]=None
        status,l,_=self.simulate(d);self.assertIn("BLOCKED",status);self.assertEqual(l.calls,[10,10]);self.assertEqual(l.actual,[10,None])
    def test_cost_mismatch_stops(self):
        d=fixture.fixture();d[0]["tokensConsumed"]=11
        status,l,_=self.simulate(d);self.assertIn("BLOCKED",status);self.assertEqual(l.calls,[10])
    def test_low_balance_stops(self):
        d=fixture.fixture();d[0]["tokensLeft"]=1
        status,l,_=self.simulate(d);self.assertIn("BLOCKED",status);self.assertEqual(l.calls,[10])
    def test_bad_market(self):
        d=fixture.fixture();d[3]["products"][0]["domainId"]=1
        self.assertIn("BLOCKED",self.simulate(d)[0])
    def test_risk(self):
        p=fixture.product(title="Battery powered cleaning brush")
        self.assertEqual(screen(p,"cleaning_brush",fixture.NOW)["result_code"],"RISK_HOLD")
    def test_food_contact(self):
        p=fixture.product(title="Dish cleaning brush")
        self.assertEqual(screen(p,"cleaning_brush",fixture.NOW)["result_code"],"RISK_HOLD")
    def test_granular_adult(self):
        p=fixture.product();p.pop("isAdultProduct")
        self.assertEqual(screen(p,"cleaning_brush",fixture.NOW)["result_code"],"ADULT_STATUS_HOLD")
    def test_granular_metadata(self):
        p=fixture.product();p["features"]=[]
        self.assertEqual(screen(p,"cleaning_brush",fixture.NOW)["result_code"],"METADATA_HOLD")
    def test_variant(self):
        p=fixture.product();p["parentAsin"]="B000000099"
        self.assertEqual(screen(p,"cleaning_brush",fixture.NOW)["result_code"],"VARIANT_OR_REDIRECT_HOLD")
    def test_family_reversed(self):
        p=fixture.product(title="Organiser for desk drawer")
        self.assertEqual(screen(p,"drawer_organiser",fixture.NOW)["result_code"],"PRELIMINARY_DEMAND_REVIEW")
    def test_category_risk(self):
        p=fixture.product();p["categoryTree"].append({"name":"Kitchen utensils"})
        self.assertEqual(screen(p,"cleaning_brush",fixture.NOW)["result_code"],"RISK_HOLD")
    def test_history_hold(self):
        p=fixture.product();p["trackingSince"]=fixture.NOW-100
        self.assertEqual(screen(p,"cleaning_brush",fixture.NOW)["result_code"],"HISTORY_OR_REFERENCE_HOLD")
    def test_scenario(self):
        r=screen(fixture.product(),"cleaning_brush",fixture.NOW)
        self.assertEqual(r["cost_ceiling_pence"],500);self.assertEqual(r["signal_months"],12)
    def test_disabled(self):
        self.assertEqual(run_live({}),"DISARMED");self.assertEqual(run_email({}),"DISARMED");self.assertEqual(purge({}),"DISARMED")
    def test_wrong_recipient(self):
        e=dict(STAGE5P_EMAIL_ENABLED="true",STAGE5P_RETENTION_ENABLED="true",BREVO_API_KEY="mock",BREVO_SENDER_EMAIL="sender@example.com",REPORT_RECIPIENT_EMAIL="other@example.com")
        self.assertEqual(run_email(e),"EMAIL_CONFIGURATION_REQUIRED")
    def test_email_accept_and_replay(self):
        l=Email();calls=[]
        def sender(subject,body,env):
            calls.append(body);self.assertNotIn("B000000",body);self.assertIn("Confirmed commercial opportunities: 0",body)
            return dict(accepted=True,message_id="mock")
        self.assertEqual(send_daily(l,sender,{}),EMAIL_SUCCESS)
        self.assertEqual(send_daily(l,sender,{}),"EMAIL_NOT_CLAIMED")
        self.assertEqual(len(calls),1)
    def test_email_uncertain(self):
        l=Email()
        def sender(*a):raise TimeoutError()
        self.assertEqual(send_daily(l,sender,{}),"EMAIL_UNCONFIRMED_NO_RETRY")
        self.assertEqual(send_daily(l,sender,{}),"EMAIL_NOT_CLAIMED")
    def test_email_payload_rejected(self):
        p=Email().email_claim();p["raw"]="private"
        with self.assertRaises(ValueError):email_report(p)
    def test_report_known_overrun(self):
        p=Email().email_claim();p["known_tokens"]=300
        self.assertIn("300",email_report(p)[1])
