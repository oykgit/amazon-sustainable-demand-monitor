import hashlib, tempfile, unittest
from pathlib import Path
from phase51a_readiness import audit
class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name)
        self.ref={'a.py':hashlib.sha256(b'abc').hexdigest()}
    def test_match_never_authorizes(self):
        (self.root/'a.py').write_bytes(b'abc'); r=audit(self.root,self.ref)
        self.assertEqual(r['counts']['MATCH'],1); self.assertFalse(r['production_ready']); self.assertFalse(r['live_authorized']); self.assertFalse(r['purchases_enabled']); self.assertIsNone(r['actual_profit_eur']); self.assertTrue(all(g['status']=='UNVERIFIED' for g in r['gates']))
    def test_missing(self): self.assertEqual(audit(self.root,self.ref)['counts']['MISSING'],1)
    def test_different(self):
        (self.root/'a.py').write_bytes(b'other'); self.assertEqual(audit(self.root,self.ref)['counts']['DIFFERENT'],1)
    def test_path_escape(self):
        with self.assertRaises(ValueError): audit(self.root,{'../secret':'0'*64})
    def test_symlink(self):
        (self.root/'a.py').symlink_to('/etc/passwd'); self.assertEqual(audit(self.root,self.ref)['counts']['UNSAFE_PATH'],1)
    def test_empty(self):
        with self.assertRaises(ValueError): audit(self.root,{})
    def test_bad_digest(self):
        with self.assertRaises(ValueError): audit(self.root,{'a.py':'x'*64})
    def test_no_mutation(self):
        (self.root/'a.py').write_bytes(b'abc'); audit(self.root,self.ref); self.assertEqual(list(self.root.iterdir()),[self.root/'a.py']); self.assertEqual((self.root/'a.py').read_bytes(),b'abc')
