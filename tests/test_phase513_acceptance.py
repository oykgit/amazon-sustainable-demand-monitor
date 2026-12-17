import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from phase513_acceptance import environment, regression, PG_FLAGS, PENDING, REQUIRED
from phase43i_readiness import FLAGS

class AcceptanceTests(unittest.TestCase):
    def env(self):
        return {**{k:"false" for k in FLAGS},**{k:"1" for k in PG_FLAGS}}
    def test_offline_env(self):
        environment(self.env())
    def test_live_secret_blocked(self):
        with self.assertRaises(ValueError):
            environment(dict(self.env(),KEEPA_API_KEY="fixture"))
    def test_live_flag_blocked(self):
        with self.assertRaises(ValueError):
            environment(dict(self.env(),PHASE42_EMAIL_ENABLED="true"))
    def test_mandatory_pg_flag(self):
        with self.assertRaises(ValueError):
            environment(dict(self.env(),PHASE51D_TEST_PG="0"))
    def test_production_gates(self):
        self.assertIn("owner_approval",PENDING)
        self.assertIn("live_acquisition",PENDING)
    def test_nonzero_exit(self):
        with self.assertRaisesRegex(ValueError,"PYTEST_NONZERO"):
            regression("missing","",1)
    def test_unexpected_skip(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"test.xml"
            p.write_text('<testsuite tests="1" failures="0" errors="0" skipped="1"><testcase classname="x" name="y"><skipped message="unapproved"/></testcase></testsuite>')
            with self.assertRaisesRegex(ValueError,"UNEXPECTED_SKIP"):
                regression(p,"",0)
    def test_duplicate_case(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"test.xml"
            p.write_text('<testsuite tests="2" failures="0" errors="0" skipped="0"><testcase classname="x" name="y"/><testcase classname="x" name="y"/></testsuite>')
            with self.assertRaisesRegex(ValueError,"DUPLICATE_CASE"):
                regression(p,"",0)
    def test_floor(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"test.xml"
            p.write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase classname="x" name="y"/></testsuite>')
            with self.assertRaisesRegex(ValueError,"TEST_FLOOR"):
                regression(p,"",0)
    def test_required_stage(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"test.xml"
            p.write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase classname="x" name="y"/></testsuite>')
            with self.assertRaisesRegex(ValueError,"REQUIRED_PHASE"):
                regression(p,"",0,minimum=1)
