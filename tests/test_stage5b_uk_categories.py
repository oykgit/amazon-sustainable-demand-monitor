import ast
import pathlib
import unittest
from stage5b_uk_categories import fixture, screen, registry, report, PROPOSED_FAMILIES, SAFE_TITLE

class CategoryPolicyTests(unittest.TestCase):
    def assert_status(self, expected, **updates):
        result = screen(fixture(**updates))
        self.assertEqual(result["status"], expected)
        for key in ("provider_category_verified", "non_ingestible_verified", "commercial_eligible", "live_authorized", "purchases_enabled"):
            self.assertIs(result[key], False)

    def test_allowed_fixture(self): self.assert_status("OFFLINE_POLICY_MATCH")
    def test_declared_ingestion(self): self.assert_status("EXCLUDED_INGESTIBLE", ingestible=True)
    def test_animal_ingestion(self): self.assert_status("EXCLUDED_INGESTIBLE", intended_uses=["animal_ingestion"])
    def test_explicit_medicine(self): self.assert_status("EXCLUDED_INGESTIBLE", intended_uses=["medicine"])
    def test_exclusion_precedence(self): self.assert_status("EXCLUDED_INGESTIBLE", ingestible=True, category=None, market=None)
    def test_unknown_ingestion(self): self.assert_status("HOLD", ingestible=None)
    def test_strings_not_booleans(self): self.assert_status("HOLD", ingestible="false")
    def test_integer_not_boolean(self): self.assert_status("HOLD", ingestible=0)
    def test_unknown_use(self): self.assert_status("HOLD", intended_uses=[])
    def test_bad_use(self): self.assert_status("HOLD", intended_uses=[{}])
    def test_extra_use(self): self.assert_status("HOLD", intended_uses=["non_ingestible_general_use", "unknown"])
    def test_food_term(self): self.assert_status("HOLD", title="Food storage box", family="nonfood_storage_box")
    def test_coffee_term(self): self.assert_status("HOLD", title="Coffee drawer organiser")
    def test_unicode_term(self): self.assert_status("HOLD", title="Ｆｏｏｄ storage box")
    def test_pet_treat_title(self): self.assert_status("HOLD", title="Pet treats")
    def test_cosmetic(self): self.assert_status("HOLD", intended_uses=["cosmetic"])
    def test_chemical(self): self.assert_status("HOLD", title="Detergent cleaning cloth")
    def test_battery(self): self.assert_status("HOLD", title="Battery drawer organiser")
    def test_bad_title(self): self.assert_status("HOLD", title="Drawer organiser\x00")
    def test_unknown_title(self): self.assert_status("HOLD", title="New multipurpose product")
    def test_bundle_requires_review(self): self.assert_status("HOLD", title="Drawer organiser and bonus item")
    def test_unknown_category(self): self.assert_status("HOLD", category="other")
    def test_malformed_category(self): self.assert_status("HOLD", category={})
    def test_wrong_family(self): self.assert_status("HOLD", family="binder_clip")
    def test_explicit_provider_id(self): self.assert_status("HOLD", provider_category_id="123")
    def test_wrong_market(self): self.assert_status("HOLD", market="IE")
    def test_wrong_domain(self): self.assert_status("HOLD", domain=3)
    def test_domain_type(self): self.assert_status("HOLD", domain="2")
    def test_real_input_withheld(self): self.assert_status("HOLD", evidence_kind="PROVIDER_REPORTED_UNVERIFIED")
    def test_nonmapping(self): self.assertEqual(screen(None)["status"], "HOLD")
    def test_registry_empty(self):
        r=registry()
        self.assertEqual(r["verified_provider_category_ids"], [])
        self.assertEqual(r["approved_for_live_research"], [])
        self.assertIs(r["provider_registration_enabled"], False)
    def test_policy_taxonomy(self):
        self.assertEqual(set(PROPOSED_FAMILIES), {"household_accessories", "office_accessories", "storage_accessories"})
        self.assertEqual(set(SAFE_TITLE), {f for fs in PROPOSED_FAMILIES.values() for f in fs})
    def test_every_family(self):
        titles = ["Cleaning brush","Clothes pegs","Cleaning cloth","Drawer handle","Document folder","Desk organizer","Binder clip","Cable clips","Drawer organiser","Storage basket","Storage boxes","Wardrobe divider"]
        for (category, family), title in zip(((c,f) for c,fs in PROPOSED_FAMILIES.items() for f in fs), titles):
            with self.subTest(family=family):
                self.assert_status("OFFLINE_POLICY_MATCH", category=category, family=family, title=title)
    def test_report_safety(self):
        r=report()
        for k in ("provider_requests","paid_calls","production_database_writes","emails_sent","verified_opportunities","orders_placed"):
            self.assertEqual(r[k],0)
        self.assertIs(r["production_ready"],False)
        self.assertIs(r["live_enabled"],False)

if __name__ == "__main__":
    unittest.main()
