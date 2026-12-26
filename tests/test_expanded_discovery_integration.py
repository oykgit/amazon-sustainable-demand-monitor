import copy
import unittest
import broad_discovery_plan as plan
from expanded_discovery_integration import rehearse_day, rehearse_campaign, RehearsalBlocked


def fixture(day, n=20):
    searches = {
        f.key: {"asinList": [f"B{day:01d}{i:02d}{j:06d}" for j in range(n)],
                "tokensConsumed": 10, "tokensLeft": 1200}
        for i, f in enumerate(plan.families(day))
    }
    details = plan.detail_plan(day, {f: r["asinList"] for f, r in searches.items()})
    batches = [{"tokensConsumed": b["planned_tokens"], "tokensLeft": 1200,
                "products": [{"asin": a, "domainId": 2, "title": "Synthetic only"}
                             for a in b["params"]["asin"].split(",")]}
               for b in details["batches"]]
    return searches, batches


class IntegrationTests(unittest.TestCase):
    def test_full_campaign(self):
        r = rehearse_campaign({d: fixture(d) for d in range(1, 8)})
        self.assertEqual((r["requests"], r["tokens"]), (133, 980))
        allfamilies = [f for run in r["runs"] for f in run["families"].values()]
        self.assertEqual(len(allfamilies), 49)
        self.assertEqual(sum(f["details_received"] for f in allfamilies), 490)
        self.assertEqual(sum(f["group"] == "Pet accessories" for f in allfamilies), 7)
        self.assertEqual(sum(f["eligibility_review_required"] for f in allfamilies), 490)
        self.assertFalse(r["commercial_eligible"])
        self.assertFalse(r["live_authorized"])
        self.assertEqual(r["provider_calls"], 0)
        self.assertNotIn("Synthetic only", str(r))
        self.assertNotIn("B100000000", str(r))

    def test_empty(self):
        r = rehearse_day(1, *fixture(1, 0))
        self.assertEqual((r["requests"], r["tokens"]), (7, 70))

    def test_missing_detail_is_held(self):
        s, b = fixture(1)
        b[0]["products"].pop()
        r = rehearse_day(1, s, b)
        self.assertEqual(sum(f["missing_details"] for f in r["families"].values()), 1)
        self.assertFalse(r["commercial_eligible"])

    def test_search_rejects_malformed(self):
        for change in ({"tokensConsumed": 11}, {"tokensConsumed": True},
                       {"tokensLeft": -1}, {"error": "HTTP error"},
                       {"asinList": ["invalid"]}):
            s, b = fixture(1)
            next(iter(s.values())).update(change)
            with self.assertRaises(RehearsalBlocked):
                rehearse_day(1, s, b)

    def test_detail_identity_and_cost(self):
        for change in ({"asin": "B000000000"}, {"domainId": 1}, {"domainId": True}):
            s, b = fixture(1)
            b[0]["products"][0].update(change)
            with self.assertRaises(RehearsalBlocked):
                rehearse_day(1, s, b)
        s, b = fixture(1)
        b[0]["tokensConsumed"] += 1
        with self.assertRaises(RehearsalBlocked):
            rehearse_day(1, s, b)

    def test_duplicate_and_extra_batch(self):
        s, b = fixture(1)
        b[0]["products"][1] = copy.deepcopy(b[0]["products"][0])
        with self.assertRaises(RehearsalBlocked):
            rehearse_day(1, s, b)
        s, b = fixture(1)
        with self.assertRaises(RehearsalBlocked):
            rehearse_day(1, s, b + b[:1])

    def test_balance(self):
        s, b = fixture(1)
        next(iter(s.values()))["tokensLeft"] = 0
        with self.assertRaises(RehearsalBlocked):
            rehearse_day(1, s, b)

    def test_campaign_exact_days(self):
        with self.assertRaises(RehearsalBlocked):
            rehearse_campaign({**{d: fixture(d) for d in range(1, 8)}, 8: fixture(1)})
        with self.assertRaises(RehearsalBlocked):
            rehearse_campaign({d: fixture(d) for d in range(1, 7)})


if __name__ == "__main__":
    unittest.main()
