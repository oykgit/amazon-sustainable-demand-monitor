import copy
from datetime import datetime, timezone
import unittest
import broad_discovery_plan as plan
import expanded_discovery_screen as screen
from expanded_campaign import execute, SUCCESS, BLOCKED, run_live
from test_stage5o_product_discovery import product, NOW

class Ledger:
    def __init__(self, day=1):
        self.day=day; self.state="ARMED"; self.cost=[]; self.actual=[]; self.rows=None
    def claim(self):
        if self.state != "ARMED": return None
        self.state="CLAIMED"
        return {"campaign_day":self.day,"deadline":datetime(2099,1,1,tzinfo=timezone.utc)}
    def authorize_send(self, step, cost):
        if self.state!="CLAIMED" or len(self.cost)!=len(self.actual) or step!=len(self.cost)+1: return False
        self.cost.append(cost); return True
    def settle(self, step, actual, accepted):
        if step!=len(self.cost) or len(self.actual)!=step-1: return False
        self.actual.append(actual)
        if not accepted: self.state="BLOCKED"
        return True
    def block(self):
        self.state="BLOCKED"; return True
    def finish(self, rows):
        if self.state!="CLAIMED" or len(self.actual)!=len(self.cost):return False
        self.rows=rows; self.state="COMPLETE";return True

def fixture(day=1,n=20):
    fs=plan.families(day)
    results={f.key:[f"B{day:01d}{i:02d}{j:06d}" for j in range(n)] for i,f in enumerate(fs)}
    search=[dict(tokensConsumed=10,tokensLeft=1200,asinList=results[f.key]) for f in fs]
    detail=plan.detail_plan(day,results)
    batches=[]
    for b in detail["batches"]:
        products=[]
        for a in b["params"]["asin"].split(","):
            f=screen.FAMILIES[detail["assigned_families"][a]]
            p=product(a,f.term)
            p["categoryTree"]=[{"name":sorted(screen.ROOTS[f.group])[0]},{"name":"General accessories"}]
            products.append(p)
        batches.append(dict(tokensConsumed=b["planned_tokens"],tokensLeft=1200,products=products))
    return search+batches

def simulate(responses,day=1):
    l=Ledger(day); it=iter(responses)
    def fetch(req,deadline,gate):
        assert gate()
        return next(it)
    return execute(l,fetch,NOW), l, fetch

class ExpandedTests(unittest.TestCase):
    def item(self, family, title, root=None, leaf="General accessories"):
        p=product(title=title)
        p["categoryTree"]=[{"name":root or sorted(screen.ROOTS[screen.FAMILIES[family].group])[0]},{"name":leaf}]
        return p
    def test_all_families_have_policy(self):
        self.assertEqual(len(screen.CONCEPTS),49)
        self.assertEqual(set(screen.CONCEPTS), set(screen.FAMILIES))
        for f in screen.FAMILIES.values():
            self.assertIn(f.group,screen.ROOTS)
    def test_old_families_and_new(self):
        for family,title in [("cleaning_brush","manual household cleaning brush"),("document_folder","office document folder"),("storage_basket","household storage basket"),("pet_supply_organiser","pet accessory storage organiser"),("pet_waste_bag_dispenser","dog waste bag dispenser"),("pet_hair_remover","manual household pet hair removal roller")]:
            r=screen.screen(self.item(family,title),family,NOW)
            self.assertEqual(r["result_code"],"PRELIMINARY_DEMAND_REVIEW",(family,r))
            self.assertEqual(r["signal_months"],12)
    def test_exclusions_and_unknown_root(self):
        for title in ("pet food accessory storage organiser","dog medicine waste bag dispenser","dog battery powered waste bag dispenser","dog flea waste bag dispenser","dog waste bag dispenser with leash"):
            r=screen.screen(self.item("pet_waste_bag_dispenser",title),"pet_waste_bag_dispenser",NOW)
            self.assertEqual(r["result_code"],"RISK_HOLD")
            self.assertIsNone(r["asin"])
        p=self.item("document_folder","office document folder",root="Unknown")
        self.assertEqual(screen.identity_code(p,"document_folder"),"CATEGORY_REVIEW_HOLD")
        p=self.item("storage_basket","pet storage basket")
        self.assertEqual(screen.identity_code(p,"storage_basket"),"RISK_HOLD")
    def test_specific_holds(self):
        p=self.item("pet_waste_bags","unscented dog waste bags")
        self.assertEqual(screen.identity_code(p,"pet_waste_bags"),"MATERIAL_OR_USE_REVIEW_HOLD")
        p=self.item("pet_hair_remover","pet hair removal roller")
        self.assertEqual(screen.identity_code(p,"pet_hair_remover"),"CATEGORY_REVIEW_HOLD")
        p=self.item("document_folder","office stapler")
        self.assertEqual(screen.identity_code(p,"document_folder"),"FAMILY_HOLD")
    def test_history_and_metadata(self):
        p=self.item("document_folder","office document folder");p["trackingSince"]=NOW-100
        self.assertEqual(screen.screen(p,"document_folder",NOW)["result_code"],"HISTORY_OR_REFERENCE_HOLD")
        p["isAdultProduct"]=None
        self.assertEqual(screen.identity_code(p,"document_folder"),"ADULT_STATUS_HOLD")
    def test_campaign_full_and_repeat(self):
        tokens=requests=rows=0
        for day in range(1,8):
            result,l,fetch=simulate(fixture(day),day)
            self.assertEqual(result,SUCCESS); self.assertEqual(len(l.rows),70)
            self.assertEqual(execute(l,fetch,NOW),"CLAIM_BLOCKED")
            tokens+=sum(l.actual); requests+=len(l.cost);rows+=len(l.rows)
        self.assertEqual((tokens,requests,rows),(980,133,490))
    def test_no_candidates(self):
        result,l,_=simulate(fixture(n=0))
        self.assertEqual(result,SUCCESS);self.assertEqual(l.rows,[]);self.assertEqual(l.cost,[10]*7)
    def test_bad_cost_and_timeout(self):
        for bad in (None,dict(tokensConsumed=11,tokensLeft=1200,asinList=[])):
            r=fixture();r[2]=bad
            status,l,_=simulate(r)
            self.assertEqual(status,BLOCKED);self.assertEqual(len(l.cost),3);self.assertIsNone(l.rows)
    def test_wrong_market_or_duplicate(self):
        for key,value in (("domainId",1),("asin","B000000000")):
            r=fixture();r[7]["products"][0][key]=value
            status,l,_=simulate(r)
            self.assertEqual(status,BLOCKED);self.assertEqual(len(l.cost),8)
    def test_permit_and_missing_product(self):
        l=Ledger()
        self.assertEqual(execute(l,lambda *a: fixture()[0],NOW),BLOCKED)
        self.assertEqual(l.cost,[])
        r=fixture();r[7]["products"].pop()
        status,l,_=simulate(r);self.assertEqual(status,SUCCESS)
        self.assertEqual(sum(x["result_code"]=="MISSING_PRODUCT" for x in l.rows),1)
    def test_disabled(self):
        self.assertEqual(run_live({"EXPANDED_DISCOVERY_ENABLED":"true"}),"EXPANDED_LIVE_NOT_RELEASED")
