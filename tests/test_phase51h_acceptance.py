import unittest
from phase51h_acceptance import check_log, require, GROUPS, BLOCKERS
class Acceptance(unittest.TestCase):
    def test_valid(self): check_log('test_x (X) ... ok\nRan 1 test in 0.1s\nOK\n',1)
    def test_skip(self):
        with self.assertRaises(ValueError): check_log('test_x (X) ... skipped\nRan 1 test in 0.1s\nOK (skipped=1)',1)
    def test_wrong_count(self):
        with self.assertRaises(ValueError): check_log('Ran 2 tests in 0.1s\nOK\n',1)
    def test_traceback(self):
        with self.assertRaises(ValueError): check_log('test_x (X) ... ok\nRan 1 test in 0.1s\nOK\nTraceback (most recent call last):',1)
    def test_missing_result(self):
        with self.assertRaises(ValueError): check_log('Ran 1 test in 0.1s\nOK\n',1)
    def test_gate(self):
        with self.assertRaises(ValueError): require(False,'BLOCKED')
    def test_total(self): self.assertEqual(sum(GROUPS.values()),245)
    def test_blockers(self): self.assertGreaterEqual(len(BLOCKERS),10)
