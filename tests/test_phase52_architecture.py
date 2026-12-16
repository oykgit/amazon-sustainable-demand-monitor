import unittest,tempfile
from pathlib import Path
from phase52_architecture import validate,report,MODULES
NOW='2026-12-16T12:00:00Z'
def fixture():
    return dict(marketplace='UK',asin='TEST000001',kind='INDIVIDUAL_REVIEW',source='fixture:phase52',source_id='review:1',collected='2026-12-16T00:00:00Z',expires='2026-12-17T00:00:00Z',period_start='2026-12-01T00:00:00Z',period_end='2026-12-15T00:00:00Z',evidence_kind='SIMULATED',payload=dict(rating=2,text='Synthetic handle complaint',language='en'))
def topic():
    r=fixture(); r.update(kind='AGGREGATE_TOPIC',payload=dict(topic='handle',sentiment='NEGATIVE',mentions=4,denominator=None,denominator_definition=None)); return r
class Architecture(unittest.TestCase):
    def invalid(self,r):
        with self.assertRaises(ValueError): validate(r,NOW)
    def test_review(self): self.assertEqual(validate(fixture(),NOW)['review_count'],1)
    def test_aggregate(self): self.assertIsNone(validate(topic(),NOW)['review_count'])
    def test_live(self): r=fixture();r['evidence_kind']='LIVE';self.invalid(r)
    def test_source(self): r=fixture();r['source']='AMAZON_FEEDBACK';self.invalid(r)
    def test_marketplace(self): r=fixture();r['marketplace']='IE';self.invalid(r)
    def test_identity(self): r=fixture();r['asin']='bad';self.invalid(r)
    def test_expiry(self): r=fixture();r['expires']=NOW;self.invalid(r)
    def test_future(self): r=fixture();r['collected']='2026-12-16T13:00:00Z';self.invalid(r)
    def test_naive(self): r=fixture();r['collected']='2026-12-16T00:00:00';self.invalid(r)
    def test_rating(self): r=fixture();r['payload']['rating']=True;self.invalid(r)
    def test_extra_personal_field(self): r=fixture();r['payload']['reviewer_name']='Synthetic';self.invalid(r)
    def test_mixed_contract(self): r=topic();r['payload']['text']='Synthetic';self.invalid(r)
    def test_denominator(self): r=topic();r['payload'].update(denominator=2,denominator_definition='mentions');self.invalid(r)
    def test_valid_denominator(self): r=topic();r['payload'].update(denominator=10,denominator_definition='synthetic reviewed items');self.assertIsNone(validate(r,NOW)['review_count'])
    def test_dedup(self): self.assertEqual(validate(fixture(),NOW),validate(fixture(),NOW))
    def test_conflict(self):
        r=fixture();a=validate(r,NOW);r['payload']['text']='Different synthetic text';b=validate(r,NOW);self.assertEqual(a['identity'],b['identity']);self.assertNotEqual(a['digest'],b['digest'])
    def test_inventory_missing(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): report(d)
    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            for f in MODULES:
                p=Path(d)/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('fixture')
            r=report(d);self.assertEqual(len(r['inventory']),12);self.assertFalse(r['live_enabled']);self.assertIsNone(r['reviews_analysed']);self.assertEqual(r['authorized_spend_eur'],0)
