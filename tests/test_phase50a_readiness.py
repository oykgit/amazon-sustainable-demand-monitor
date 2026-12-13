import unittest,tempfile
from pathlib import Path
from phase50a_readiness import inventory,sha,audit,WORKFLOWS
import json
class TestReadiness(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'.github/workflows').mkdir(parents=True)
            expected={}
            for n in WORKFLOWS:
                p=root/'.github/workflows'/n;p.write_text('expected');expected[n]=sha(p)
            self.assertTrue(all(r['status']=='MATCHES_ARCHIVE' for r in inventory(root,expected)))
            p=root/'.github'/WORKFLOWS[0];p.write_text('expected');self.assertEqual(inventory(root,expected)[0]['status'],'MISPLACED_IDENTICAL')
            p.write_text('different');self.assertEqual(inventory(root,expected)[0]['status'],'MISPLACED_DIFFERENT')
            a=root/'.github/workflows'/WORKFLOWS[0];a.write_text('different');self.assertEqual(inventory(root,expected)[0]['status'],'ACTIVE_DIFFERS_FROM_ARCHIVE')
            a.unlink();self.assertEqual(inventory(root,expected)[0]['status'],'ACTIVE_MISSING')
    def test_audit_never_authorizes(self):
        r=audit(Path('.'),json.loads(Path('fixtures/phase50a/workflow-fingerprints.json').read_text()))
        self.assertEqual(r['activation_status'],'BLOCKED');self.assertFalse(r['live_authorized']);self.assertFalse(r['production_ready']);self.assertFalse(r['purchases_enabled']);self.assertTrue(all(g['status']=='UNVERIFIED' for g in r['integration_gates']))
