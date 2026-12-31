import os
import unittest
from datetime import date
from unittest.mock import patch
from expanded_puckator_feed import allowed, parse, match, main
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
        self.assertTrue(allowed("https://www.puckator.co.uk/feed?id=secret"))
        for url in ("http://puckator.co.uk/feed", "https://puckator.co.uk.evil.com/feed", "https://evil@puckator.co.uk/feed","https://puckator.co.uk:444/feed","https://puckator.co.uk/feed#x"):
            self.assertFalse(allowed(url))
    @patch.dict(os.environ, {"PUCKATOR_UK_FEED_ENABLED":"false"},clear=True)
    @patch("expanded_puckator_feed.download")
    def test_disabled_no_fetch(self, fetch):
        self.assertEqual(main(),0)
        fetch.assert_not_called()
    def test_registry(self):
        reg=registry(date(2026,12,31))
        self.assertEqual(reg[0]["Company registration"],"ACTIVE_REGISTRATION_CHECKED")
        self.assertTrue(all(r["Reliability"]=="NOT_ESTABLISHED" for r in reg))
        self.assertEqual(registry(date(2027,2,1))[0]["Company registration"],"REGISTRATION_CHECK_STALE")
