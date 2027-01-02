import copy
import json
import unittest
from expanded_rejection_recovery import assess, audit_batch
from expanded_discovery_screen import screen
from test_stage5o_product_discovery import product, NOW

FAMILY="cleaning_brush"
def sample():
    p=product()
    p.update(parentAsin="B000000002",isRedirectASIN=False,
        variations=[{"asin":p["asin"],"attributes":[{"dimension":"Size","value":"Small"}]}],
        categoryTree=[{"name":"Home & Kitchen"},{"name":"Cleaning brushes"}],
        lastSoldUpdate=NOW)
    start=NOW-365*1440
    p["monthlySoldHistory"]=[v for m in range(12) for v in (start+m*365//12*1440+1,50+m*50)]
    return p

class RecoveryTests(unittest.TestCase):
    def test_specific_child_research_lead_not_pass(self):
        p=sample()
        original=copy.deepcopy(p)
        assert screen(p,FAMILY,NOW)["result_code"]=="VARIANT_OR_REDIRECT_HOLD"
        assert assess(p,FAMILY,NOW)==dict(baseline="VARIANT_OR_REDIRECT_HOLD",
            route="CHILD_RESEARCH_LEAD",reason="VARIANT_HISTORY_AND_PRICE_RANK_REVIEW_READY")
        assert p==original
        assert audit_batch([(p,FAMILY)],NOW)["additional_preliminary_passes"]==0

    def test_redirect_requires_explicit_child(self):
        for flag in [True,None,"false",0]:
            with self.subTest(case=(flag,)):
                p=sample();p["isRedirectASIN"]=flag
                assert assess(p,FAMILY,NOW)["route"]=="REDIRECT_EVIDENCE_REQUIRED"

    def test_ambiguous_identity_held(self):
        for change in ["same_parent","missing_parent","missing_child","duplicate","parent_in_children","bad_sibling","duplicate_dimension","blank_attribute"]:
            with self.subTest(case=(change,)):
                p=sample()
                if change=="same_parent":p["parentAsin"]=p["asin"]
                elif change=="missing_parent":p["parentAsin"]=None
                elif change=="missing_child":p["variations"][0]["asin"]="B000000003"
                elif change=="duplicate":p["variations"].append(copy.deepcopy(p["variations"][0]))
                elif change=="parent_in_children":p["variations"].append({"asin":p["parentAsin"]})
                elif change=="bad_sibling":p["variations"].append({"asin":"not-an-asin"})
                elif change=="duplicate_dimension":p["variations"][0]["attributes"].append({"dimension":"SIZE","value":"Large"})
                elif change=="blank_attribute":p["variations"][0]["attributes"][0]["value"]=" "
                assert assess(p,FAMILY,NOW)["route"] in {"CHILD_IDENTITY_EVIDENCE_REQUIRED","VARIANT_ATTRIBUTES_REQUIRED"}

    def test_child_attribute_exclusion(self):
        for value in ["Battery powered","Food contact","Medical","Ingestible","Electric"]:
            with self.subTest(case=(value,)):
                p=sample();p["variations"][0]["attributes"][0]["value"]=value
                assert assess(p,FAMILY,NOW)["route"]=="POLICY_EXCLUSION"

    def test_evidence_requirements(self):
        for mutation, expected in [
            ({"monthlySoldHistory":[]}, "VARIANT_HISTORY_REQUIRED"),
            ({"monthlySoldHistory":[NOW-20,50]}, "VARIANT_INDEPENDENT_DEMAND_REQUIRED"),
            ({"lastSoldUpdate":NOW-50000}, "VARIANT_HISTORY_REQUIRED"),
            ({"parentAsinHistory":[str(NOW-1),"B000000003"]}, "VARIANT_PARENT_HISTORY_REQUIRED"),
            ({"csv":[]}, "COMPARABLE_HISTORY_REQUIRED"),
            ({"categoryTree":[{"name":"Unknown"},{"name":"Brushes"}]}, "CATEGORY_EVIDENCE_REQUIRED"),
            ({"title":"electric cleaning brush"}, "POLICY_EXCLUSION"),
            ({"title":"Office stapler"}, "FAMILY_RELEVANCE_HOLD"),
        ]:
            with self.subTest(case=(mutation,expected,)):
                p=sample();p.update(mutation)
                assert assess(p,FAMILY,NOW)["route"]==expected

    def test_material_review_not_bypassed(self):
        p=sample();p["title"]="washable pet bedding cover"
        p["categoryTree"]=[{"name":"Pet supplies"},{"name":"Bedding"}]
        assert assess(p,"pet_bedding_cover",NOW)["route"]=="MATERIAL_SAFETY_EVIDENCE_REQUIRED"

    def test_ordinary_existing_screen_unchanged(self):
        p=product()
        assert assess(p,FAMILY,NOW)["route"]=="EXISTING_PRELIMINARY"
        p["title"]="electric cleaning brush"
        assert assess(p,FAMILY,NOW)["route"]=="POLICY_EXCLUSION"
        assert assess(None,FAMILY,NOW)["route"]=="PRODUCT_DETAILS_REQUIRED"

    def test_70_aggregate_no_private_values_or_network(self):
        items=[]
        for i in range(70):
            p=sample();p["asin"]=f"B{i+100:09d}";p["variations"][0]["asin"]=p["asin"]
            if i>=44:p["title"]="electric cleaning brush"
            elif i>=3:p["monthlySoldHistory"]=[NOW-30,100]
            items.append((p,FAMILY))
        result=audit_batch(items,NOW)
        assert result["screened"]==70
        assert result["routes"]=={"CHILD_RESEARCH_LEAD":3,"VARIANT_INDEPENDENT_DEMAND_REQUIRED":41,"POLICY_EXCLUSION":26}
        assert result["provider_requests"]==result["tokens"]==result["additional_preliminary_passes"]==0
        assert sum(result["baseline"].values())==sum(result["reasons"].values())==70
        encoded=json.dumps(result)
        assert all(p["asin"] not in encoded and p["title"] not in encoded for p,_ in items)

    def test_invalid_batch_and_duplicate_rejected(self):
        with self.assertRaises(ValueError):audit_batch([(sample(),FAMILY)]*2,NOW)
        with self.assertRaises(ValueError):audit_batch([(None,FAMILY)]*71,NOW)
        with self.assertRaises(ValueError):assess(sample(),"unknown",NOW)
        with self.assertRaises(ValueError):audit_batch([],True)

