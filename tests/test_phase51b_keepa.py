import json, tempfile, unittest
from pathlib import Path
from phase51b_keepa import normalize, run, selection, DOMAIN, MAX_BYTES

FIXTURE = Path('fixtures/phase51b/finder.json')

def raw(**changes):
    d = {'asinList':['TEST000001'], 'totalResults':1}; d.update(changes)
    return json.dumps(d).encode()

class KeepaTests(unittest.TestCase):
    def test_domain(self): self.assertEqual(DOMAIN,2)
    def test_price(self):
        self.assertEqual((selection()['current_NEW_gte'],selection()['current_NEW_lte']),(800,3500))
    def test_filters(self):
        s=selection(); self.assertEqual(s['perPage'],50); self.assertEqual(s['page'],0)
        self.assertIs(s['isHazMat'],False); self.assertIs(s['isAdultProduct'],False)
        self.assertEqual(s['productType'],0)
    def test_duplicates(self): self.assertEqual(normalize(FIXTURE.read_bytes())['duplicate_rows'],1)
    def test_invalid(self): self.assertEqual(normalize(FIXTURE.read_bytes())['invalid_rows'],1)
    def test_unique(self): self.assertEqual(normalize(FIXTURE.read_bytes())['unique_asins'],3)
    def test_unknown_classification(self):
        for p in normalize(FIXTURE.read_bytes())['products']:
            self.assertIsNone(p['ingestible']); self.assertIsNone(p['title'])
            self.assertFalse(p['commercial_eligible']); self.assertFalse(p['verified_opportunity'])
            self.assertEqual(p['evidence_kind'],'SIMULATED')
    def test_error(self):
        with self.assertRaises(ValueError): normalize(raw(error={'type':'invalidParameter'}))
    def test_excess(self):
        with self.assertRaises(ValueError): normalize(raw(asinList=['TEST000001']*51,totalResults=51))
    def test_size(self):
        with self.assertRaises(ValueError): normalize(b' '* (MAX_BYTES+1))
    def test_total(self):
        for v in (False,-1,0,'1',None):
            with self.assertRaises(ValueError): normalize(raw(totalResults=v))
    def test_empty(self): self.assertEqual(normalize(raw(asinList=[],totalResults=0))['unique_asins'],0)
    def test_missing_tokens(self): self.assertIsNone(normalize(raw())['simulated_tokens_left'])
    def test_bad_tokens(self):
        for v in (True,'5',1.2):
            with self.assertRaises(ValueError): normalize(raw(tokensLeft=v))
    def test_live_block(self):
        r=run('live',Path('/not-present')); self.assertEqual(r['status'],'BLOCKED'); self.assertEqual(r['network_attempts'],0)
    def test_offline(self):
        r=run('offline',FIXTURE); self.assertEqual(r['status'],'OFFLINE_KEEPA_CONTRACT_READY')
        for k in ('network_attempts','actual_tokens_consumed','database_writes','emails_sent','orders_placed','verified_live_opportunities'): self.assertEqual(r[k],0)
    def test_missing_file(self): self.assertEqual(run('offline',Path('/not-present'))['status'],'INVALID_FIXTURE')
    def test_invalid_json(self):
        with self.assertRaises(ValueError): normalize(b'not JSON')
