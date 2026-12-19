import copy
import json
import unittest
from unittest.mock import patch
import stage5m_category_refinement as m
import stage5j_category_discovery as j

class RefinementTests(unittest.TestCase):
    def setUp(self):
        self.s,self.b=m.fixtures()
    def inputs(self):return {f:j.response(d) for f,d in self.s.items()}
    def assess(self):return m.assess(self.inputs(),j.response(self.b))
    def family(self,f="cleaning_brush"):return self.assess()["families"][f]
    def extra(self,f,number):
        sample=next(iter(self.s[f]["categories"].values()))
        for i in range(number):
            cid=993000+len(self.b["categories"]);node=copy.deepcopy(sample);node["catId"]=cid
            self.s[f]["categories"][str(cid)]=node;self.b["categories"][str(cid)]=copy.deepcopy(node)
            self.b["categoryParents"][str(node["parent"])]["children"].append(cid)
    def test_exact_three_search_contract(self):
        self.assertEqual([x["params"]["term"] for x in m.search_plan()],["cleaning brushes","drawer organisers","storage baskets"])
        self.assertEqual(m.MAX_REQUESTS,4)
        for x in m.search_plan():
            self.assertEqual(x["endpoint"],"/search");self.assertEqual(x["params"]["domain"],2);self.assertEqual(x["params"]["type"],"category")
    def test_no_root_policy_expansion(self):
        self.assertEqual(set(m.ROOT_NAMES),{"Home & Kitchen","Kitchen & Home"})
        self.assertEqual(set(m.DEFERRED),{"nonfood_storage_box","wardrobe_divider"})
        for f in m.DEFERRED:self.assertEqual(self.family(f),"ROOT_POLICY_REVIEW_DEFERRED")
    def test_three_candidates_are_resolved(self):
        self.assertEqual(self.assess()["planned_lookup_ids"],9)
        self.assertEqual(self.family(),m.MATCH)
        self.assertEqual(self.family("drawer_organiser"),m.MATCH)
        self.assertEqual(self.family("storage_basket"),m.MATCH)
        # 5J's old candidate threshold discards the same search.
        self.assertEqual(j.discover("cleaning_brush",self.inputs()["cleaning_brush"])[1],"TOO_MANY_MATCHES_REVIEW")
    def test_exact_candidate_ids_in_memory_only(self):
        p=m.lookup_plan(self.inputs())
        self.assertEqual(set(p["params"]["category"].split(",")),set(self.b["categories"]))
        self.assertEqual(p["params"]["parents"],1)
        self.assertEqual(p["params"]["domain"],2)
    def test_saturated_group_held(self):
        f="cleaning_brush";sample=next(iter(self.s[f]["categories"].values()))
        for i in range(47):
            cid=994000+i;self.s[f]["categories"][str(cid)]={**sample,"catId":cid,"name":"Unrelated"}
        groups,status=m.assemble(self.inputs())
        self.assertEqual(status[f],"SEARCH_SATURATED_REVIEW");self.assertNotIn(f,groups)
    def test_over_limit_group_held(self):
        f="drawer_organiser";self.extra(f,3)
        groups,status=m.assemble(self.inputs())
        self.assertEqual(status[f],"TOO_MANY_MATCHES_REVIEW");self.assertNotIn(f,groups)
    def test_batch_never_truncates(self):
        self.extra("cleaning_brush",2);self.extra("drawer_organiser",2)
        groups,status=m.assemble(self.inputs())
        self.assertEqual(sum(map(len,groups.values())),10)
        self.assertEqual(len(groups["cleaning_brush"]),5);self.assertEqual(len(groups["drawer_organiser"]),5)
        self.assertEqual(status["storage_basket"],"BATCH_CAPACITY_REVIEW")
        self.assertNotIn("storage_basket",groups)
    def test_no_candidates_no_lookup(self):
        for d in self.s.values():d["categories"]={}
        self.assertIsNone(m.lookup_plan(self.inputs()))
        self.assertEqual(self.assess()["lookup_status"],"NO_LOOKUP_REQUIRED")
    def test_missing_search_no_lookup(self):
        del self.s["storage_basket"];self.assertIsNone(m.lookup_plan(self.inputs()))
    def test_unknown_search_no_lookup(self):
        self.s["unknown"]=self.s["cleaning_brush"]
        self.assertIsNone(m.lookup_plan(self.inputs()))
    def test_wrong_market_search_rejected(self):
        self.s["cleaning_brush"]["categories"]["992110"]["domainId"]=1
        g,r=m.assemble(self.inputs());self.assertNotIn("cleaning_brush",g)
        self.assertEqual(r["cleaning_brush"],"WRONG_MARKET")
    def test_cross_family_identity_conflict(self):
        node=copy.deepcopy(self.s["cleaning_brush"]["categories"]["992110"]);node["name"]="Drawer Organisers"
        self.s["drawer_organiser"]["categories"]["992110"]=node
        g,r=m.assemble(self.inputs())
        self.assertNotIn("cleaning_brush",g);self.assertNotIn("drawer_organiser",g)
        self.assertEqual(r["cleaning_brush"],"CROSS_FAMILY_ID_CONFLICT")
    def test_missing_requested_competitor_remains_unresolved(self):
        self.b["categories"].pop("992111")
        self.assertEqual(self.family(),"MULTIPLE_CANDIDATES_REVIEW")
    def test_changed_identity_remains_unresolved(self):
        self.b["categories"]["992111"]["name"]="Different"
        self.assertEqual(self.family(),"MULTIPLE_CANDIDATES_REVIEW")
    def test_unexpected_id_holds_all(self):
        self.b["categories"]["999999"]=dict(self.b["categories"]["992110"],catId=999999)
        self.assertEqual(self.assess()["lookup_status"],"UNEXPECTED_CATEGORY")
        self.assertEqual(self.family(),"LOOKUP_RESPONSE_HELD")
    def test_overlapping_parent_holds_all(self):
        self.b["categoryParents"]["992110"]=self.b["categories"]["992110"]
        self.assertEqual(self.assess()["lookup_status"],"OVERLAPPING_CATEGORY_MAPS")
    def test_bad_path_alternative_cannot_disqualify(self):
        self.b["categoryParents"]["992211"]["name"]="Wrong parent"
        self.b["categoryParents"]["992211"]["parent"]=999999
        self.assertEqual(self.family(),"MULTIPLE_CANDIDATES_REVIEW")
    def test_child_link_failure_not_disqualification(self):
        self.b["categoryParents"]["992211"]["children"]=[]
        self.assertEqual(self.family(),"MULTIPLE_CANDIDATES_REVIEW")
    def test_cycle_not_disqualification(self):
        self.b["categoryParents"]["992211"]["parent"]=992211
        self.b["categoryParents"]["992211"]["children"].append(992211)
        self.assertEqual(self.family(),"MULTIPLE_CANDIDATES_REVIEW")
    def test_two_valid_paths_held(self):
        self.b["categoryParents"]["992211"]["parent"]=992001
        self.b["categoryParents"]["992001"]["children"].append(992211)
        self.assertEqual(self.family(),"MULTIPLE_CANDIDATES_REVIEW")
    def test_root_name_not_guessed(self):
        self.b["categoryParents"]["992001"]["name"]="Home"
        self.assertNotEqual(self.family(),m.MATCH)
    def test_unsafe_ancestor_never_match(self):
        self.b["categoryParents"]["992210"]["name"]="Food"
        self.assertNotEqual(self.family(),m.MATCH)
    def test_nonleaf_never_match(self):
        self.b["categories"]["992110"]["children"]=[998877]
        self.assertNotEqual(self.family(),m.MATCH)
    def test_balance_unknown_lookup_held(self):
        self.b.pop("tokensLeft")
        self.assertEqual(self.family(),"LOOKUP_RESPONSE_HELD")
    def test_report_no_provider_data_or_network(self):
        with patch("socket.socket",side_effect=AssertionError("network forbidden")):r=m.report()
        self.assertFalse(r["production_ready"]);self.assertEqual(r["provider_requests"],0)
        self.assertFalse(r["product_non_ingestion_verified"]);self.assertFalse(m.LIVE_RELEASED)
        for secret in ("992110",'"category_id"','"parent_id"',"tokensLeft","Synthetic Other Department"):
            self.assertNotIn(secret,json.dumps(r))
    def test_internal_selection_only_unambiguous(self):
        summary,selected=m._assess_in_memory(self.inputs(),j.response(self.b))
        self.assertEqual(set(selected),set(m.TERMS))
        self.assertEqual(selected["cleaning_brush"].ident,992110)
        self.b["categories"].pop("992111")
        summary,selected=m._assess_in_memory(self.inputs(),j.response(self.b))
        self.assertNotIn("cleaning_brush",selected)
    def test_cli_no_live(self):
        with patch("sys.argv",["stage5m","--mode","live"]):
            with self.assertRaises(SystemExit):m.main()

if __name__=="__main__":unittest.main()
