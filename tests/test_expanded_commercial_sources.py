import unittest
from unittest.mock import Mock
from datetime import datetime,timezone,timedelta
from expanded_commercial_sources import *

ASIN="B000000001"
class Sources(unittest.TestCase):
    def test_allowed_routes(self):
        for op in ("catalog","offers","restrictions","fees"):
            r=amazon_request(op,ASIN,"fake",seller="A123",price_pence=1000)
            self.assertTrue(allowed(r))
        self.assertTrue(allowed(ebay_request("4006381333931","fake")))
        self.assertTrue(allowed(oauth_amazon("fake","fake","fake")))
        self.assertTrue(allowed(oauth_ebay("fake","fake")))
        self.assertFalse(allowed(Request("catalog","evil.example","/catalog/2022-04-01/items/B000000001?a=b","GET",{})))
        with self.assertRaises(ValueError):ebay_request("4006381333932","fake")
    def test_no_permit_no_socket(self):
        c=Mock();s=Mock()
        self.assertIsNone(exchange(amazon_request("catalog",ASIN,"fake"),
            deadline=datetime.now(timezone.utc)+timedelta(minutes=1),permit=lambda _:False,
            settle=s,validate=lambda v:v,connection=c))
        c.assert_not_called();s.assert_not_called()
    def test_no_retry_after_error(self):
        c=Mock();c.return_value.getresponse.return_value.status=429;s=Mock(return_value=True)
        self.assertIsNone(exchange(amazon_request("catalog",ASIN,"fake"),
            deadline=datetime.now(timezone.utc)+timedelta(minutes=1),permit=lambda _:True,
            settle=s,validate=lambda v:v,connection=c))
        self.assertEqual(c.call_count,1);s.assert_called_once_with("catalog",False)
    def test_fee_scope(self):
        p={"payload":{"FeesEstimateResult":{"Status":"Success","FeesEstimateIdentifier":{
            "MarketplaceId":MARKET,"IdType":"ASIN","IdValue":ASIN,"SellerInputIdentifier":ASIN+"-1000-FBA",
            "PriceToEstimateFees":{"ListingPrice":{"CurrencyCode":"GBP","Amount":10}}},
            "FeesEstimate":{"TotalFeesEstimate":{"CurrencyCode":"GBP","Amount":3.55}}}}}
        self.assertEqual(fee_summary(p,ASIN,1000)["fee_estimate_pence"],355)
        with self.assertRaises(ValueError):fee_summary(p,ASIN,999)
    def test_candidate_sourcing_not_quote(self):
        r=ebay_leads({"itemSummaries":[{"itemId":"v1|1|0","conditionId":"1000",
             "buyingOptions":["FIXED_PRICE"],"price":{"currency":"GBP","value":"1.20"}}]})
        self.assertEqual(r["lowest_asking_price_pence"],120)
        self.assertFalse(r["supplier_verified"])
    def test_catalog_scope(self):
        self.assertEqual(catalog_gtins({"asin":ASIN,"identifiers":[{"marketplaceId":MARKET,
              "identifiers":[{"identifierType":"EAN","identifier":"4006381333931"}]}]},ASIN),["4006381333931"])
        with self.assertRaises(ValueError):catalog_gtins({"asin":"B000000002"},ASIN)

    def test_collection_disarmed_and_no_candidate(self):
        ledger=Mock()
        self.assertEqual(collect_one({}, {}, ledger,datetime.now(timezone.utc))["status"],"SOURCE_CREDENTIALS_REQUIRED")
        ledger.claim.assert_not_called()
    def test_bounded_orchestration(self):
        e={k:"fake" for k in ("COMMERCIAL_AMAZON_CLIENT_ID","COMMERCIAL_AMAZON_CLIENT_SECRET",
              "COMMERCIAL_AMAZON_REFRESH_TOKEN","COMMERCIAL_AMAZON_SELLER_ID",
              "COMMERCIAL_EBAY_CLIENT_ID","COMMERCIAL_EBAY_CLIENT_SECRET")}
        e["COMMERCIAL_SOURCE_APPROVAL"]="AUTHORIZE_ONE_COMMERCIAL_READ_ONLY_REVIEW"
        e["COMMERCIAL_AMAZON_SELLER_ID"]="A123"
        until=datetime.now(timezone.utc)+timedelta(minutes=10)
        candidate={"status":"SOURCE_AND_COMMERCIAL_EVIDENCE_REQUIRED","asin":ASIN,
                   "observed_price_gbp":"10","expires_at":until.isoformat()}
        ledger=Mock();ledger.claim.return_value=True;ledger.finish.return_value=True
        transport=Mock(side_effect=["token",["4006381333931"],{"observed_lowest_offer_rows":2,"distinct_sellers_in_returned_sample":2},{"reported_restrictions":0},{"fee_estimate_pence":300},"ebaytoken",{"retail_lead_count":1,"lowest_asking_price_pence":123}])
        result=collect_one(candidate,e,ledger,until,transport=transport)
        self.assertEqual(result["status"],"SOURCE_LEADS_READY_REVIEW_REQUIRED")
        self.assertEqual(transport.call_count,7)
        self.assertFalse(result["confirmed"])
        transport=Mock(side_effect=["token",None])
        result=collect_one(candidate,e,ledger,until,transport=transport)
        self.assertEqual(result["status"],"UNCERTAIN_OR_BLOCKED_NO_RETRY")
        self.assertEqual(transport.call_count,2);ledger.block.assert_called_once()
