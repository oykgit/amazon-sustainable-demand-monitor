import copy
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import stage5j_category_discovery as j
from stage5c_uk_mapping import LEADS

class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.search,self.lookup=j.fixtures()
        self.family="cleaning_brush";self.id="999101";self.parent="999201";self.root="999001"
    def res(self):
        return {f:j.response(d) for f,d in self.search.items()}
    def result(self):
        return j.assess(self.res(),j.response(self.lookup))
    def decision(self):
        return self.result()["families"][self.family]
    def search_node(self): return self.search[self.family]["categories"][self.id]
    def lookup_node(self): return self.lookup["categories"][self.id]
    def add_second(self, name="Brushes", ident=999901, parent=999201):
        n=dict(self.search_node(),catId=ident,name=name,parent=parent)
        self.search[self.family]["categories"][str(ident)]=copy.deepcopy(n)
        self.lookup["categories"][str(ident)]=copy.deepcopy(n)
        if str(parent) in self.lookup["categoryParents"]:
            self.lookup["categoryParents"][str(parent)]["children"].append(ident)
    def test_fixed_search_contract(self):
        p=j.search_plan()
        self.assertEqual(len(p),5)
        for v in p:
            self.assertEqual(v["endpoint"],"/search")
            self.assertEqual(v["params"]["domain"],2)
            self.assertEqual(v["params"]["type"],"category")
            self.assertTrue(all(len(w)>=3 for w in v["params"]["term"].split()))
    def test_lookup_from_search_ids(self):
        p=j.lookup_plan(self.res())
        ids={int(x) for x in p["params"]["category"].split(",")}
        self.assertEqual(ids,{999101,999102,999103,999104,999105})
        self.assertFalse(ids&set(LEADS))
        self.assertEqual(p["params"]["parents"],1)
    def test_all_match(self):
        self.assertTrue(all(s=="STRUCTURAL_MATCH_REVIEW_ONLY" for s in self.result()["families"].values()))
    def test_in_memory_selection_only(self):
        summary,selected=j._assess_in_memory(self.res(),j.response(self.lookup))
        self.assertEqual(len(selected),5)
        self.assertEqual(selected[self.family].ident,int(self.id))
        self.assertNotIn(self.id,json.dumps(summary))
    def test_missing_category_not_selected(self):
        self.lookup["categories"].pop(self.id)
        _,selected=j._assess_in_memory(self.res(),j.response(self.lookup))
        self.assertNotIn(self.family,selected)
        self.assertEqual(len(selected),4)
    def test_partial_missing(self):
        self.lookup["categories"].pop(self.id)
        self.assertEqual(self.decision(),"LOOKUP_CATEGORY_MISSING")
        self.assertEqual(self.result()["families"]["drawer_organiser"],"STRUCTURAL_MATCH_REVIEW_ONLY")
    def test_missing_search(self):
        self.search.pop(self.family)
        self.assertEqual(self.decision(),"SEARCH_NOT_SUPPLIED")
        self.assertEqual(self.result()["planned_lookup_ids"],4)
    def test_empty_search(self):
        self.search[self.family]["categories"]={}
        self.assertEqual(self.decision(),"NO_ELIGIBLE_SEARCH_MATCH")
        self.assertEqual(self.result()["planned_lookup_ids"],4)
    def test_all_empty_no_lookup(self):
        for d in self.search.values(): d["categories"]={}
        self.assertIsNone(j.lookup_plan(self.res()))
        self.assertEqual(j.assess(self.res(),None)["lookup_status"],"NO_LOOKUP_REQUIRED")
    def test_unknown_search(self):
        self.search["other"]=self.search[self.family]
        self.assertEqual(self.decision(),"INVALID_SEARCH_PLAN")
    def test_search_wrong_market(self):
        self.search_node()["domainId"]=1
        self.assertEqual(j.discover(self.family,j.response(self.search[self.family]))[1],"WRONG_MARKET")
    def test_search_blank_placeholder(self):
        n=self.search_node();n["catId"]=2**63-1
        self.search[self.family]["categories"]={str(n["catId"]):n}
        self.assertEqual(j.discover(self.family,j.response(self.search[self.family]))[1],"INVALID_CATEGORY_IDENTITY")
    def test_search_nonbrowse(self):
        self.search_node()["isBrowseNode"]=False
        self.assertEqual(j.discover(self.family,j.response(self.search[self.family]))[1],"NO_ELIGIBLE_SEARCH_MATCH")
    def test_search_nonleaf(self):
        self.search_node()["children"]=[888]
        self.assertEqual(j.discover(self.family,j.response(self.search[self.family]))[1],"NO_ELIGIBLE_SEARCH_MATCH")
    def test_search_ingestible(self):
        self.search_node()["name"]="Food Brushes"
        self.assertEqual(j.discover(self.family,j.response(self.search[self.family]))[1],"NO_ELIGIBLE_SEARCH_MATCH")
    def test_saturated(self):
        d=self.search[self.family]
        for i in range(49):
            n=dict(self.search_node(),catId=200000+i,name="Other")
            d["categories"][str(n["catId"])]=n
        self.assertEqual(j.discover(self.family,j.response(d))[1],"SEARCH_SATURATED_REVIEW")
        d["categories"]["201000"]=dict(self.search_node(),catId=201000)
        self.assertEqual(j.discover(self.family,j.response(d))[1],"SEARCH_RESULT_LIMIT_EXCEEDED")
    def test_too_many_candidates(self):
        self.add_second(ident=999901);self.add_second(ident=999902)
        self.assertEqual(j.discover(self.family,j.response(self.search[self.family]))[1],"TOO_MANY_MATCHES_REVIEW")
    def test_ambiguous_two_matches(self):
        self.add_second()
        self.assertEqual(self.decision(),"MULTIPLE_CANDIDATES_REVIEW")
    def test_ambiguous_missing_candidate(self):
        self.add_second();del self.lookup["categories"]["999901"]
        self.assertEqual(self.decision(),"MULTIPLE_CANDIDATES_REVIEW")
    def test_one_candidate_disqualified(self):
        self.add_second(parent=999299)
        self.lookup["categoryParents"]["999299"]=dict(self.lookup["categoryParents"][self.parent],catId=999299,name="Other",children=[999901])
        self.assertEqual(self.decision(),"STRUCTURAL_MATCH_REVIEW_ONLY")
    def test_cross_family_id_conflict(self):
        d=self.search["storage_basket"];n=next(iter(d["categories"].values()))
        n["catId"]=int(self.id);d["categories"]={self.id:n}
        groups,status=j.assemble(self.res())
        self.assertNotIn(self.family,groups)
        self.assertEqual(status["storage_basket"],"CROSS_FAMILY_ID_CONFLICT")
    def test_lookup_extra_id_global_hold(self):
        self.lookup["categories"]["222"]=dict(self.lookup_node(),catId=222)
        self.assertEqual(self.result()["lookup_status"],"UNEXPECTED_CATEGORY")
        self.assertEqual(self.decision(),"LOOKUP_RESPONSE_HELD")
    def test_lookup_overlap(self):
        self.lookup["categoryParents"][self.id]=self.lookup_node()
        self.assertEqual(self.result()["lookup_status"],"OVERLAPPING_CATEGORY_MAPS")
    def test_changed_name(self):
        self.lookup_node()["name"]="Cleaning Brushes"
        self.assertEqual(self.decision(),"SEARCH_LOOKUP_IDENTITY_CHANGED")
    def test_changed_parent(self):
        self.lookup_node()["parent"]=999202
        self.assertEqual(self.decision(),"SEARCH_LOOKUP_IDENTITY_CHANGED")
    def test_parent_missing(self):
        del self.lookup["categoryParents"][self.parent]
        self.assertEqual(self.decision(),"MISSING_ANCESTOR")
    def test_parent_label(self):
        self.lookup["categoryParents"][self.parent]["name"]="Other"
        self.assertEqual(self.decision(),"PARENT_LABEL_MISMATCH")
    def test_parent_child_link(self):
        self.lookup["categoryParents"][self.parent]["children"]=[]
        self.assertEqual(self.decision(),"PARENT_CHILD_LINK_MISMATCH")
    def test_root_name_changed(self):
        self.lookup["categoryParents"][self.root]["name"]="Other"
        self.assertEqual(self.decision(),"ROOT_LABEL_MISMATCH")
    def test_unsafe_ancestor(self):
        p=self.lookup["categoryParents"][self.parent]
        p["parent"]=999998
        self.lookup["categoryParents"]["999998"]=dict(p,catId=999998,parent=999001,name="Food",children=[int(self.parent)])
        self.lookup["categoryParents"][self.root]["children"].append(999998)
        self.assertEqual(self.decision(),"ANCESTOR_POLICY_REJECTED")
    def test_loop(self):
        r=self.lookup["categoryParents"][self.root];r["parent"]=int(self.parent)
        self.lookup["categoryParents"][self.parent]["children"].append(int(self.root))
        self.assertEqual(self.decision(),"INVALID_PARENT_CHAIN")
    def test_lookup_wrong_market_global_hold(self):
        self.lookup_node()["domainId"]=1
        self.assertEqual(self.result()["lookup_status"],"WRONG_MARKET")
    def test_gzip_and_invalid_json(self):
        r=j.SyntheticResponse(body=gzip.compress(json.dumps(self.search[self.family]).encode()),encoding="gzip")
        self.assertEqual(j.discover(self.family,r)[1],"PARENT_LOOKUP_REQUIRED")
        self.assertEqual(j.discover(self.family,j.SyntheticResponse(body=b'not JSON'))[1],"INVALID_JSON")
    def test_duplicate_keys(self):
        r=j.SyntheticResponse(body=b'{"tokensConsumed":1,"tokensConsumed":0}')
        self.assertEqual(j.discover(self.family,r)[1],"DUPLICATE_JSON_KEY")
    def test_cost_overrun(self):
        self.search[self.family]["tokensConsumed"]=2
        self.assertEqual(j.discover(self.family,j.response(self.search[self.family]))[1],"TOKEN_ACCOUNTING_UNEXPECTED")
    def test_bad_balance(self):
        self.search[self.family]["tokensLeft"]=-1
        self.assertEqual(j.discover(self.family,j.response(self.search[self.family]))[1],"BALANCE_UNKNOWN_OR_NEGATIVE")
    def test_transport_status(self):
        self.assertEqual(j.discover(self.family,j.SyntheticResponse(status=429))[1],"HTTP_TOKENS_OR_RATE_LIMIT")
        self.assertEqual(j.discover(self.family,j.SyntheticResponse(transport_failure="secret"))[1],"TRANSPORT_UNCERTAIN")
    def test_no_sensitive_output(self):
        self.lookup_node()["name"]="SECRET_PROVIDER_NAME"
        r=json.dumps(self.result())
        for s in ("SECRET_PROVIDER_NAME",self.id,self.parent,"tokensLeft","categoryParents"):
            self.assertNotIn(s,r)
    def test_report_no_network(self):
        with patch("socket.socket",side_effect=AssertionError("network forbidden")):
            r=j.report()
        self.assertEqual(r["provider_requests"],0)
        self.assertEqual(r["paid_calls"],0)
        self.assertEqual(r["planned_max_tokens"],6)
        self.assertEqual(r["production_database_writes"],0)
        for field in ("live_enabled","production_ready","category_registration_enabled","commercial_research_enabled","purchases_enabled","product_non_ingestion_verified","independent_root_corroboration"):
            self.assertIs(r[field],False)
        self.assertEqual(r["verified_provider_category_ids"],[])
    def test_cli_no_live(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json"
            with patch("sys.argv",["stage5j","--output",str(p),"--mode","live"]):
                with self.assertRaises(SystemExit) as cm: j.main()
            self.assertEqual(cm.exception.code,2)
            self.assertFalse(p.exists())
if __name__=="__main__": unittest.main()
