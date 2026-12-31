import unittest
from unittest.mock import Mock,patch
from datetime import datetime,timezone
import json
from expanded_puckator_matching import index_json,match,assess_batch
from expanded_campaign_operations import run_live, APPROVAL, OLDER_DISABLED, RETENTION_REQUIRED
from expanded_puckator_feed import PRODUCT_URL
CODE="04006381333931"
ROW={"sku":"ITEM1","barcode":"4006381333931","Stock Level":"100","price":"2.50","qty_increment":"5"}

def raw(*rows):return json.dumps(list(rows)).encode()

class Matching(unittest.TestCase):
    def test_exact_lead_only(self):
        index,counts=index_json(raw(ROW))
        self.assertEqual(match(CODE,index),{"status":"EXACT_GTIN_CATALOGUE_LEAD","supplier_item":"ITEM1","price_pence":250,"stock":100,"order_increment":5})
    def test_duplicate_invalid_duplicate_and_collision_hold(self):
        other=dict(ROW,sku="ITEM2")
        for r in (other,dict(other,price="bad"),dict(other,stock_level="1")):
            idx,_=index_json(raw(ROW,r))
            self.assertEqual(match(CODE,idx),{"status":"CATALOGUE_MATCH_HELD"})
    def test_missing_qty_and_bad_price_hold(self):
        for r in (dict(ROW,qty_increment=None),dict(ROW,price="0"),dict(ROW,qty_increment="101")):
            with self.assertRaises(ValueError):index_json(raw(r))
    def test_batch_one_fetch(self):
        fetch=Mock(return_value=raw(ROW))
        results=assess_batch([None,"HOLD",CODE,"00000000000001"],datetime(2099,1,1,tzinfo=timezone.utc),fetch)
        self.assertEqual(results[1]["status"],"PRODUCT_IDENTIFIER_OR_PACK_HOLD")
        self.assertEqual(results[2]["status"],"EXACT_GTIN_CATALOGUE_LEAD")
        self.assertEqual(results[3]["status"],"NO_EXACT_CATALOGUE_MATCH")
        fetch.assert_called_once()
        fetch.reset_mock()
        assess_batch([None,"HOLD"],datetime(2099,1,1,tzinfo=timezone.utc),fetch)
        fetch.assert_not_called()
    def test_missing_approval_prevents_claim(self):
        env={"EXPANDED_UK_DISCOVERY_ENABLED":"true","EXPANDED_UK_APPROVAL":APPROVAL,
             "EXPANDED_UK_RETENTION_ENABLED":"true","STAGE5D_KEEPA_API_KEY":"test",
             "STAGE5D_LEDGER_URL":"test","PUCKATOR_UK_AUTOMATED_MATCHING_ENABLED":"true",
             "PUCKATOR_UK_FEED_URL":PRODUCT_URL,"PUCKATOR_UK_EMAIL":"u","PUCKATOR_UK_PASSWORD":"p"}
        env.update({k:"false" for k in OLDER_DISABLED});env.update({k:"true" for k in RETENTION_REQUIRED})
        with patch("expanded_campaign_operations.connection"),patch("expanded_campaign_operations.Ledger") as ledger:
            self.assertEqual(run_live(env),"PUCKATOR_MATCHING_CONFIGURATION_REQUIRED")
            ledger.return_value.claim.assert_not_called()
