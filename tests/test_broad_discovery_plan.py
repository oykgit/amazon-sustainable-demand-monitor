import unittest
from broad_discovery_plan import *

class OfflinePlan(unittest.TestCase):
    def fixtures(self, day=1, n=20):
        return {f.key: [f"B{i*n+j:09d}" for j in range(n)] for i,f in enumerate(families(day))}
    def test_coverage(self):
        flat=[f for day in DAYS for f in day]
        self.assertEqual(len(flat),49)
        self.assertEqual(len({f.key for f in flat}),49)
        self.assertEqual(len({f.term for f in flat}),49)
        self.assertTrue(all(len(day)==7 for day in DAYS))
        self.assertGreaterEqual(len({f.group for f in flat}),10)
    def test_seven_day_budget(self):
        plans=[detail_plan(d,self.fixtures(d)) for d in range(1,8)]
        self.assertEqual(sum(p["planned_tokens"] for p in plans),980)
        self.assertEqual(sum(p["planned_requests"] for p in plans),133)
        self.assertEqual(sum(len(p["assigned_families"]) for p in plans),490)
    def test_daily_bound(self):
        p=detail_plan(1,self.fixtures())
        self.assertEqual((p["planned_requests"],p["planned_tokens"]), (19,140))
        self.assertEqual(len(p["batches"]),12)
        self.assertTrue(all(len(x["params"]["asin"].split(","))<=6 for x in p["batches"]))
    def test_across_families_dedup(self):
        r=self.fixtures(); first=next(iter(r.values()))
        r={k:list(first) for k in r}
        p=detail_plan(1,r)
        self.assertEqual(len(p["assigned_families"]),20)
        self.assertEqual(p["planned_tokens"],90)
    def test_empty(self):
        p=detail_plan(1,self.fixtures(n=0))
        self.assertEqual((p["planned_requests"],p["planned_tokens"]),(7,70))
        self.assertEqual(p["batches"],[])
    def test_missing_extra_families(self):
        r=self.fixtures();r.pop(next(iter(r)))
        with self.assertRaises(ValueError):detail_plan(1,r)
        r=self.fixtures();r["unknown"]=[]
        with self.assertRaises(ValueError):detail_plan(1,r)
    def test_invalid_ids(self):
        for bad in (["bad"],["B000000001"]*2,[None],[f"B{j:09d}" for j in range(21)]):
            r=self.fixtures();r[next(iter(r))]=bad
            with self.assertRaises(ValueError):detail_plan(1,r)
    def test_day_bounds(self):
        for invalid in (0,8,True,1.0):
            with self.assertRaises(ValueError):search_plan(invalid)
    def test_no_live_authority(self):
        self.assertFalse(detail_plan(1,self.fixtures())["live_authorized"])
        self.assertFalse(detail_plan(1,self.fixtures())["commercial_eligible"])
        self.assertEqual(summary()["provider_calls"],0)
    def test_pet_families(self):
        self.assertEqual(len(PET_FAMILIES),7)
        self.assertEqual(len({f.key for f in PET_FAMILIES}),7)
        self.assertTrue(all(sum(f.group=="Pet accessories" for f in day)==1 for day in DAYS))
        self.assertTrue(all(not any(word in f.term.split() for word in ("food","treats","supplements","medicines")) for f in PET_FAMILIES))
        self.assertFalse(summary()["live_authorized"])
    def test_existing_request_contract(self):
        for day in range(1,8):
            self.assertTrue(all(x["params"]["domain"]==2 and x["params"]["asins-only"]==1 for x in search_plan(day)))
            self.assertTrue(all(x["params"]["domain"]==2 and x["params"]["days"]==400 and x["params"]["history"]==1 for x in detail_plan(day,self.fixtures(day))["batches"]))

if __name__=="__main__": unittest.main()
