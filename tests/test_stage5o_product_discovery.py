import gzip
import json
import unittest
from datetime import datetime,timezone
from stage5o_product_discovery import *

NOW=8400000
IDS=["B00000000"+str(i) for i in range(1,7)]
def product(asin=IDS[0],title="Manual household cleaning brush"):
    start=NOW-400*1440
    csv=[None]*12
    csv[1]=[start,1500]
    csv[3]=[v for i in range(401) for v in (start+i*1440,10000+(i%2)*1000)]
    csv[11]=[start,3]
    return dict(asin=asin,domainId=2,title=title,categoryTree=[{"name":"Home & Kitchen"},{"name":"Household supplies"}],
                features=["Manual household use"],productType=0,isAdultProduct=False,trackingSince=start,lastUpdate=NOW,
                csv=csv,salesRankReference=12345678901,salesRankReferenceHistory=[start,12345678901])
class Fake:
    def __init__(self):self.state="ARMED";self.calls=[];self.actual=[];self.rows=None;self.pending=None
    def claim(self):
        if self.state!="ARMED":return None
        self.state="CLAIMED";return datetime(2099,1,1,tzinfo=timezone.utc)
    def authorize_send(self,step,cost):
        if self.state!="CLAIMED" or self.pending or step!=len(self.calls)+1:return False
        self.calls.append(cost);self.pending=(step,cost);return True
    def settle(self,step,actual,accepted,reason):
        if not self.pending or step!=self.pending[0] or accepted and actual!=self.pending[1]:return False
        self.pending=None;self.actual.append(actual)
        if not accepted:self.state="BLOCKED"
        return True
    def block(self,reason):self.state="BLOCKED";return True
    def finish(self,rows):
        if self.state!="CLAIMED" or self.pending:return False
        self.state="COMPLETE";self.rows=rows;return True

def fixture(empty=False):
    a=[dict(tokensConsumed=10,tokensLeft=100,asinList=[] if empty else IDS[i:i+2]) for i in (0,2,4)]
    if not empty:
        p=[product(v,["Manual household cleaning brush","Desk drawer organiser","Household storage basket"][i//2]) for i,v in enumerate(IDS)]
        a.append(dict(tokensConsumed=6,tokensLeft=94,products=p))
    return a
def simulate(data):
    l=Fake();it=iter(data)
    def fetch(plan,d,gate):
        assert valid_plan(plan)
        assert gate()
        return next(it)
    status=execute(l,fetch,NOW)
    return status,l,fetch

class ProductTests(unittest.TestCase):
    def test_exact_cost_and_shape(self):
        status,l,fetch=simulate(fixture())
        self.assertEqual(status,SUCCESS);self.assertEqual(l.calls,[10,10,10,6]);self.assertEqual(len(l.rows),6)
        self.assertTrue(all(r["result_code"]=="PRELIMINARY_DEMAND_REVIEW" for r in l.rows))
        self.assertEqual(l.rows[0]["cost_ceiling_pence"],500)
        self.assertEqual(execute(l,fetch,NOW),"CLAIM_BLOCKED")
    def test_empty(self):
        status,l,_=simulate(fixture(True));self.assertEqual(status,SUCCESS);self.assertEqual(l.rows,[]);self.assertEqual(l.calls,[10]*3)
    def test_bad_cost(self):
        d=fixture();d[1]["tokensConsumed"]=11
        s,l,_=simulate(d);self.assertIn("BLOCKED",s);self.assertEqual(l.actual,[10,11]);self.assertIsNone(l.rows)
    def test_uncertain(self):
        d=fixture();d[0]=None
        s,l,_=simulate(d);self.assertIn("BLOCKED",s);self.assertEqual(l.actual,[None]);self.assertEqual(len(l.calls),1)
    def test_balance(self):
        d=fixture();d[0]["tokensLeft"]=9
        s,l,_=simulate(d);self.assertIn("BLOCKED",s);self.assertEqual(l.calls,[10])
    def test_wrong_market(self):
        d=fixture();d[-1]["products"][0]["domainId"]=1
        self.assertIn("BLOCKED",simulate(d)[0])
    def test_duplicate_product(self):
        d=fixture();d[-1]["products"].append(d[-1]["products"][0])
        self.assertIn("BLOCKED",simulate(d)[0])
    def test_cross_search_dedupe(self):
        d=fixture();d[1]["asinList"]=IDS[:2];d[2]["asinList"]=IDS[:2]
        d[-1]["tokensConsumed"]=2;d[-1]["products"]=d[-1]["products"][:2]
        s,l,_=simulate(d);self.assertEqual(s,SUCCESS);self.assertEqual(l.calls,[10,10,10,2])
    def test_missing_product(self):
        d=fixture();d[-1]["products"].pop()
        s,l,_=simulate(d);self.assertEqual(s,SUCCESS);self.assertEqual(l.rows[-1]["result_code"],"MISSING_PRODUCT")
    def test_excluded(self):
        for title in ("Electric cleaning brush","Baby storage basket","Food drawer organiser","Dish cleaning brush"):
            r=screen(product(title=title),"cleaning_brush",NOW)
            self.assertEqual(r["result_code"],"IDENTITY_OR_SAFETY_HOLD");self.assertIsNone(r["asin"])
    def test_adult_or_variant(self):
        for extra in ({"isAdultProduct":True},{"isAdultProduct":None},{"parentAsin":"B000000099"},{"productType":1}):
            self.assertEqual(screen({**product(),**extra},"cleaning_brush",NOW)["result_code"],"IDENTITY_OR_SAFETY_HOLD")
    def test_missing_ref(self):
        p=product();p.pop("salesRankReferenceHistory")
        self.assertEqual(screen(p,"cleaning_brush",NOW)["result_code"],"HISTORY_OR_REFERENCE_HOLD")
    def test_category_keyed_rank(self):
        p=product();p.pop("salesRankReferenceHistory");p["salesRanks"]={str(p["salesRankReference"]):p["csv"][3]}
        self.assertEqual(screen(p,"cleaning_brush",NOW)["result_code"],"PRELIMINARY_DEMAND_REVIEW")
    def test_changed_ref(self):
        p=product();p["salesRankReferenceHistory"] += [NOW-1000,1234]
        self.assertEqual(screen(p,"cleaning_brush",NOW)["result_code"],"HISTORY_OR_REFERENCE_HOLD")
    def test_missing_year(self):
        p=product();p["trackingSince"]=NOW-200*1440
        self.assertEqual(screen(p,"cleaning_brush",NOW)["result_code"],"HISTORY_OR_REFERENCE_HOLD")
    def test_no_rank_improvements(self):
        p=product();p["csv"][3]=[NOW-400*1440,10000]
        self.assertEqual(screen(p,"cleaning_brush",NOW)["result_code"],"DEMAND_PROXY_HOLD")
    def test_unavailable_price(self):
        p=product();p["csv"][1]=[NOW-400*1440,-1]
        self.assertEqual(screen(p,"cleaning_brush",NOW)["result_code"],"DEMAND_PROXY_HOLD")
    def test_price_outside_pilot(self):
        p=product();p["csv"][1]=[NOW-400*1440,5000]
        self.assertEqual(screen(p,"cleaning_brush",NOW)["result_code"],"PRICE_OR_COMPETITION_HOLD")
    def test_strict_json(self):
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'[]'):
            with self.assertRaises(ValueError):decode(raw,"")
        self.assertEqual(decode(gzip.compress(b'{"x":1}'),"gzip"),{"x":1})
    def test_plan_and_default_locks(self):
        self.assertTrue(valid_plan(batch_plan(IDS)))
        self.assertFalse(valid_plan(("/product",{"domain":2,"asin":IDS[0],"offers":20})))
        self.assertEqual(run_live({}),"DISARMED")
        self.assertEqual(purge({}),"DISARMED")
