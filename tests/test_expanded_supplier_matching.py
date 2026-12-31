import io
import unittest
from unittest.mock import Mock
from datetime import datetime,timezone,timedelta
from openpyxl import Workbook
from expanded_supplier_matching import EXPECTED,gtin,identity,parse,match,assess_batch
from expanded_indicative_analysis import assess
from expanded_discovery_screen import screen
from expanded_campaign import execute,SUCCESS
from test_expanded_campaign import Ledger,fixture
from test_stage5o_product_discovery import product,NOW

CODE='4006381333931'
def workbook(*rows):
    w=Workbook();s=w.active;s.append(EXPECTED[:32])
    for row in rows:s.append([row.get(k) for k in EXPECTED[:32]])
    b=io.BytesIO();w.save(b);return b.getvalue()

def entry(**kw):
    return {'Item No':'TEST-1','Stock Level':100,'Item Name':'Test product','Price':1.25,'Barcode':CODE,'Min Order Qty':5,'Assortment':False,'Discontinued':False,**kw}

def product_with_id():
    return dict(product(),eanList=[CODE],packageQuantity=1,numberOfItems=1)

class SupplierTests(unittest.TestCase):
    def test_exact_identity(self):
        self.assertEqual(gtin(CODE),'04006381333931')
        self.assertIsNone(gtin(CODE[:-1]+'2'))
        self.assertIsNone(identity(dict(product_with_id(),packageQuantity=2)))
        self.assertIsNone(identity(dict(product_with_id(),eanList=[CODE,'5012345678900'])))
        self.assertEqual(identity(product_with_id()),gtin(CODE))
    def test_parse_match_and_scenario(self):
        idx,stats=parse(workbook(entry()))
        self.assertEqual(stats['eligible_rows'],1)
        p=product_with_id();p['fbaFees']={'lastUpdate':NOW,'pickAndPackFee':250};p['referralFeePercentage']=15
        fee=assess(p,screen(p,'cleaning_brush',NOW),NOW)
        result=match(gtin(CODE),fee,idx)
        self.assertEqual(result['status'],'INDICATIVE_RESELLING_SCENARIO')
        self.assertEqual(result['quantity'],25)
        self.assertEqual(result['capital_gbp_pence'],7804)
        self.assertEqual(result['landed_pence'],313)
        self.assertEqual(result['net_pence'],262)
        self.assertEqual(result['capital_eur_cents'],9755)
    def test_duplicate_and_discontinued(self):
        idx,_=parse(workbook(entry(),entry(**{'Item No':'TEST-2','Discontinued':True})))
        self.assertEqual(match(gtin(CODE),None,idx)['status'],'CATALOGUE_MATCH_HELD')
        idx,_=parse(workbook(entry(**{'Assortment':True})))
        self.assertEqual(match(gtin(CODE),None,idx)['status'],'EXACT_GTIN_CATALOGUE_LEAD')
        idx,_=parse(workbook(entry(**{'Stock Level':1})))
        self.assertEqual(match(gtin(CODE),None,idx)['status'],'CATALOGUE_MATCH_HELD')
    def test_no_fetch_without_eligible(self):
        fetch=Mock()
        self.assertEqual(assess_batch([None,'HOLD'],[None,None],datetime.now(timezone.utc)+timedelta(minutes=3),fetch),[None,{'status':'PRODUCT_IDENTIFIER_OR_PACK_HOLD'}])
        fetch.assert_not_called()
    def test_uncertain_feed_does_not_retry(self):
        fetch=Mock(side_effect=TimeoutError)
        self.assertEqual(assess_batch([gtin(CODE)]*2,[None]*2,datetime.now(timezone.utc)+timedelta(minutes=3),fetch),[{'status':'SUPPLIER_FEED_UNAVAILABLE'}]*2)
        fetch.assert_called_once()
    def test_campaign_same_allowance(self):
        class Enhanced(Ledger):
            def finish_with_previews(self,rows,previews):return self.finish(rows)
            def finish_with_supplier(self,rows,previews,supplier):
                self.supplier=supplier;return self.finish(rows)
        l=Enhanced();responses=iter(fixture())
        def fetch(req,deadline,gate):
            assert gate()
            response=next(responses)
            for p in response.get('products',[]):
                p.update(eanList=[CODE],packageQuantity=1,numberOfItems=1)
            return response
        supplier=Mock(return_value=workbook(entry()))
        self.assertEqual(execute(l,fetch,NOW,supplier_fetch=supplier),SUCCESS)
        self.assertEqual(sum(l.actual),140);self.assertEqual(len(l.cost),19)
        self.assertEqual(len(l.supplier),70);supplier.assert_called_once()
        self.assertIn('EXACT_GTIN_CATALOGUE_LEAD',[x['status'] for x in l.supplier if x])
