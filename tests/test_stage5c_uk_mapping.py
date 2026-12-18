import copy
import json
import unittest
from stage5c_uk_mapping import LEADS, CONFLICT_IDS, fixture, validate, proposed_registry, report

class MappingTests(unittest.TestCase):
    def setUp(self):
        self.root,self.lookup=fixture()
        self.cid=str(next(iter(LEADS)))
        self.node=self.lookup["categories"][self.cid]
        self.parent=self.lookup["categoryParents"][str(self.node["parent"])]
    def check(self, status="HOLD"):
        r=validate(json.dumps(self.root).encode(),json.dumps(self.lookup).encode())
        self.assertEqual(r["status"],status)
        self.assertEqual(r["verified_provider_category_ids"],[])
        self.assertEqual(r["approved_for_live_research"],[])
        self.assertIs(r["live_enabled"],False)
        self.assertIs(r["provider_origin_authenticated"],False)
        return r
    def test_all_structural_matches(self):
        r=self.check("OFFLINE_MAPPING_STRUCTURE_READY")
        self.assertEqual(len(r["structural_matches"]),5)
        self.assertTrue(all(x["future_finder_filter"]=="categories_include" for x in r["structural_matches"]))
    def test_wrong_market(self): self.node["domainId"]=1; self.check()
    def test_string_market(self): self.node["domainId"]="2"; self.check()
    def test_wrong_id(self): self.node["catId"]=1; self.check()
    def test_wrong_name(self): self.node["name"]="Medicines"; self.check()
    def test_wrong_parent(self): self.node["parent"]=1; self.check()
    def test_promo_node(self): self.node["isBrowseNode"]=False; self.check()
    def test_nonleaf(self): self.node["children"]=[44]; self.check()
    def test_missing_children(self): del self.node["children"]; self.check()
    def test_bad_children(self): self.node["children"]=["4"]; self.check()
    def test_missing_category(self): del self.lookup["categories"][self.cid]; self.check()
    def test_missing_ancestor(self): del self.lookup["categoryParents"][str(self.node["parent"])]; self.check()
    def test_parent_label(self): self.parent["name"]="Electrical"; self.check()
    def test_parent_link(self): self.parent["children"]=[]; self.check()
    def test_parent_cycle(self):
        self.parent["parent"]=self.parent["catId"]
        self.parent["children"].append(self.parent["catId"])
        r=self.check()
        self.assertIn("INVALID_PARENT_CHAIN",[v["reason"] for v in r["withheld"]])
    def test_root_name(self): next(iter(self.root["categories"].values()))["name"]="Grocery"; self.check()
    def test_root_not_root(self): next(iter(self.root["categories"].values()))["parent"]=4; self.check()
    def test_root_missing(self): self.root["categories"]={}; self.check()
    def test_root_link(self): next(iter(self.root["categories"].values()))["children"]=[]; self.check()
    def test_token_overrun(self): self.lookup["tokensConsumed"]=2; self.check()
    def test_token_missing(self): del self.lookup["tokensConsumed"]; self.check()
    def test_token_boolean(self): self.lookup["tokensConsumed"]=True; self.check()
    def test_provider_error(self): self.lookup["error"]={"message":"rejected"}; self.check()
    def test_unknown_node(self):
        x=copy.deepcopy(self.node); x["catId"]=560800; self.lookup["categories"]["560800"]=x; self.check()
    def test_overlap(self): self.lookup["categoryParents"][self.cid]=self.node; self.check()
    def test_invalid_json(self): self.assertEqual(validate(b"{",b"{}")["status"],"HOLD")
    def test_duplicate_keys(self): self.assertEqual(validate(b'{"tokensConsumed":0,"tokensConsumed":1}',b"{}")["status"],"HOLD")
    def test_nonfinite_json(self): self.assertEqual(validate(b'{"tokensConsumed":NaN}',b"{}")["status"],"HOLD")
    def test_bounded_input(self): self.assertEqual(validate(b" "*2000001,b"{}")["status"],"HOLD")
    def test_registry(self):
        r=proposed_registry()
        self.assertEqual(len(r["candidate_nodes"]),5)
        self.assertEqual(len(r["unmapped_families"]),7)
        self.assertIn(560800,CONFLICT_IDS)
        self.assertNotIn(560800,LEADS)
        self.assertFalse(r["provider_registration_enabled"])
        self.assertFalse(r["approved_for_live_research"])
    def test_plan(self):
        p=proposed_registry()["planned_lookup"]
        self.assertEqual(p["authorized_requests"],0)
        self.assertEqual(p["documented_total_tokens"],2)
        self.assertEqual(p["domain"],2)
        self.assertEqual(p["requests"][0],{"category":"0","parents":0})
        self.assertEqual(p["requests"][1]["parents"],1)
        self.assertEqual(set(map(int,p["requests"][1]["category"].split(","))),set(LEADS))
    def test_report_safety(self):
        r=report()
        self.assertEqual(r["evidence_kind"],"SIMULATED")
        for key in ("provider_requests","paid_calls","production_database_writes","orders_placed","verified_opportunities"):
            self.assertEqual(r[key],0)
        self.assertFalse(r["production_ready"])

if __name__=="__main__": unittest.main()
