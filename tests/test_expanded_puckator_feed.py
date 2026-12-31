import os
import unittest
from datetime import date
from unittest.mock import patch
from expanded_puckator_feed import allowed, parse, match, main, diagnose, download, AUTH_URL, PRODUCT_URL, APPROVAL
from expanded_supplier_registry import registry

HEADER = b"Product Code,EAN,Stock Level,Price,Enforced\n"
ROW = b"ITEM1,4006381333931,50,2.50,5\n"
CODE = "04006381333931"

class TestPuckator(unittest.TestCase):
    def test_lead(self):
        idx, counts = parse(HEADER + ROW)
        self.assertEqual(counts["eligible_rows"], 1)
        result = match(CODE, idx)
        self.assertEqual(result["price_pence"], 250)
        self.assertEqual(result["landed_cost"], "UNVERIFIED")
        self.assertEqual(result["pack_identity"], "UNVERIFIED")
    def test_duplicate_invalid_still_holds(self):
        idx, _ = parse(HEADER+ROW+b"ITEM2,4006381333931,0,2.00,5\n")
        self.assertEqual(match(CODE,idx)["status"], "CATALOGUE_MATCH_HELD")
    def test_bad_contract(self):
        for raw in (HEADER.replace(b"EAN",b"Barcode")+ROW, HEADER+ROW+b"extra,too\n", HEADER):
            with self.assertRaises(ValueError):
                parse(raw)
    def test_url(self):
        self.assertTrue(allowed(PRODUCT_URL))
        for url in ("http://puckator.co.uk/feed", "https://puckator.co.uk.evil.com/feed", "https://evil@puckator.co.uk/feed","https://puckator.co.uk:444/feed","https://puckator.co.uk/feed#x"):
            self.assertFalse(allowed(url))
    @patch.dict(os.environ, {"PUCKATOR_UK_FEED_ENABLED":"false"},clear=True)
    @patch("expanded_puckator_feed.download")
    def test_disabled_no_fetch(self, fetch):
        self.assertEqual(main(),0)
        fetch.assert_not_called()
    def test_documented_auth_one_fetch(self):
        calls=[]
        def fake(url,**kwargs):
            calls.append((url,kwargs))
            return b'"abcdefghijklmnopqrstuv"' if url==AUTH_URL else b'[{"sku":"private-product"}]'
        raw=download(PRODUCT_URL,"example@example.invalid","test-only",fake)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][0],AUTH_URL)
        self.assertEqual(calls[0][1]["method"],"POST")
        self.assertEqual(calls[1][0],PRODUCT_URL)
        self.assertEqual(calls[1][1]["headers"]["Authorization"],"Bearer abcdefghijklmnopqrstuv")
        self.assertNotIn("data",calls[1][1])
        stats,ready=diagnose(raw)
        self.assertTrue(ready)
        self.assertNotIn("private-product",str(stats))
    def test_wrong_url_never_authenticates(self):
        with patch("expanded_puckator_feed.request_json") as fetch:
            with self.assertRaises(ValueError):
                download(PRODUCT_URL+"?x=1","example@example.invalid","test-only",fetch)
            fetch.assert_not_called()
    def test_diagnostic_safe_output(self):
        stats,ready=diagnose(b'{"products":[{"Product Model":"X","EAN Barcode":"123","unknown_private_identifier":"SENSITIVE"}]}')
        self.assertTrue(ready)
        self.assertEqual(stats["first_row_shape"]["recognized_keys"],["eanbarcode","productmodel"])
        self.assertNotIn("SENSITIVE",str(stats))
        self.assertNotIn("unknown_private_identifier",str(stats))
        with self.assertRaises(ValueError):
            diagnose(b'[{"sku":"a","sku":"b"}]')
        self.assertFalse(diagnose(b'{"message":"invalid"}')[1])
    @patch.dict(os.environ, {"PUCKATOR_UK_FEED_ENABLED":"true"},clear=True)
    @patch("expanded_puckator_feed.download")
    def test_enabled_without_approval_no_fetch(self,fetch):
        self.assertEqual(main(),0)
        fetch.assert_not_called()
    def test_aggregate_contract_no_secrets(self):
        raw=b'[{"sku":"ITEM1","barcode":"4006381333931","Stock Level":12,"price":2.50,"qty_increments":"3","unknown":"secret"},{"sku":"ITEM2","barcode":"4006381333931","stock_level":0,"price":"2.00","qty_increments":2}]'
        stats,ready=diagnose(raw)
        self.assertTrue(ready)
        c=stats["matching_contract"]
        self.assertEqual(c["field_counts"]["price"]["valid_positive_price"],2)
        self.assertEqual(c["field_counts"]["stocklevel"]["valid_nonnegative_integer"],2)
        self.assertEqual(c["field_counts"]["qtyincrements"]["valid_positive_integer"],2)
        self.assertEqual(c["duplicate_valid_text_barcodes"],1)
        self.assertNotIn("ITEM1",str(stats))
        self.assertNotIn("4006381333931",str(stats))
        self.assertNotIn("secret",str(stats))
    def test_numeric_barcodes_and_collisions_held(self):
        raw=b'[{"barcode":4006381333931,"price":true,"Stock Level":5,"stock_level":1,"qty_increment":"bad"}]'
        stats,_=diagnose(raw)
        c=stats["matching_contract"]
        self.assertEqual(c["unique_valid_text_barcodes"],0)
        self.assertEqual(c["rows_with_normalized_collision"],1)
        self.assertNotIn("valid_positive_price",c["field_counts"]["price"])
        self.assertNotIn("valid_positive_integer",c["field_counts"]["qtyincrement"])
    def test_registry(self):
        reg=registry(date(2026,12,31))
        self.assertEqual(reg[0]["Company registration"],"ACTIVE_REGISTRATION_CHECKED")
        self.assertTrue(all(r["Reliability"]=="NOT_ESTABLISHED" for r in reg))
        self.assertEqual(registry(date(2027,2,1))[0]["Company registration"],"REGISTRATION_CHECK_STALE")
