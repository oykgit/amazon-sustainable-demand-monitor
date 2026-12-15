import ast
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from phase51a_auth import TOKEN, SESSION, INPUT, RETRY, IDLE, MAX_AGE, login, valid, require_login, configured

ROOT = Path(__file__).resolve().parents[1]
ENV = {TOKEN: 'ab'*32}
class Stop(Exception): pass
class Fake:
    def __init__(self,state=None,logout=False): self.session_state = {} if state is None else state; self.logout=logout
    def stop(self): raise Stop()
    def rerun(self): raise Stop()
    def button(self,*a,**k): return self.logout
    def __getattr__(self,name):
        from contextlib import nullcontext
        return lambda *a,**k: nullcontext()

class AuthTests(unittest.TestCase):
    def signed(self):
        s={INPUT:ENV[TOKEN]}; self.assertTrue(login(s,ENV,100)); return s
    def test_missing_and_malformed(self):
        for env in ({},{TOKEN:'short'},{TOKEN:'A'*64},{TOKEN:'g'*64}): self.assertFalse(configured(env))
    def test_login(self):
        s=self.signed(); self.assertNotIn(INPUT,s); self.assertNotIn(ENV[TOKEN],str(s)); self.assertTrue(valid(s,ENV,101))
    def test_wrong_and_delay(self):
        s={INPUT:'x'*64,'private':'data'}; self.assertFalse(login(s,ENV,100)); self.assertNotIn('private',s); self.assertNotIn(INPUT,s); self.assertEqual(s[RETRY],105)
        s[INPUT]=ENV[TOKEN]; self.assertFalse(login(s,ENV,104)); s[INPUT]=ENV[TOKEN]; self.assertTrue(login(s,ENV,105))
    def test_unicode(self): self.assertFalse(login({INPUT:'é'*64},ENV,100))
    def test_rotation(self): self.assertFalse(valid(self.signed(),{TOKEN:'cd'*32},101))
    def test_idle(self): self.assertFalse(valid(self.signed(),ENV,100+IDLE))
    def test_absolute(self):
        s=self.signed(); s[SESSION]['last']=100+MAX_AGE-1; self.assertFalse(valid(s,ENV,100+MAX_AGE))
    def test_time_reversal(self): self.assertFalse(valid(self.signed(),ENV,99))
    def test_missing_gate(self):
        s={'private':'data'}
        with self.assertRaises(Stop): require_login(Fake(s),{},lambda:100)
        self.assertEqual(s,{})
    def test_denied_gate(self):
        with self.assertRaises(Stop): require_login(Fake(),ENV,lambda:100)
    def test_logout_clears(self):
        s=self.signed(); s['private']='data'
        with self.assertRaises(Stop): require_login(Fake(s,True),ENV,lambda:101)
        self.assertEqual(s,{})
    def test_authorized(self):
        s=self.signed(); self.assertTrue(require_login(Fake(s),ENV,lambda:101)); self.assertEqual(s[SESSION]['last'],101)
    def test_boundary_order(self):
        tree=ast.parse((ROOT/'app.py').read_text()); gate=tree.body[4]
        self.assertIsInstance(gate,ast.If); self.assertEqual(ast.unparse(gate.test),'not require_login(st)'); self.assertEqual(ast.unparse(gate.body[0]),'st.stop()')
        self.assertEqual([ast.unparse(x) for x in tree.body[:3]],['import io','import streamlit as st','from phase51a_auth import require_login'])
        self.assertIn('st.set_page_config',ast.unparse(tree.body[3])); self.assertIn('provider_readiness',ast.unparse(tree.body[5]))

@unittest.skipUnless(os.environ.get('PHASE51_RUNTIME_TEST')=='1','Hosted Streamlit runtime required')
class RuntimeTests(unittest.TestCase):
    def test_full_app_denied(self):
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ,ENV):
            at=AppTest.from_file(str(ROOT/'app.py')).run(); self.assertFalse(at.exception); self.assertEqual(len(at.metric),0); self.assertEqual(len(at.button),1); self.assertEqual(at.button[0].label,'Sign in')
    def test_session_runtime(self):
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ,ENV):
            at=AppTest.from_string('import streamlit as st\nfrom phase51a_auth import require_login\nif require_login(st): st.metric("Protected", 1)').run()
            self.assertFalse(at.exception); self.assertEqual(len(at.metric),0)
            at.text_input[0].set_value('cd'*32); at.button[0].click().run(); self.assertFalse(at.exception); self.assertEqual(len(at.metric),0)
            # New independent session avoids the intentionally enforced retry delay.
            at=AppTest.from_string('import streamlit as st\nfrom phase51a_auth import require_login\nif require_login(st): st.metric("Protected", 1)').run()
            at.text_input[0].set_value(ENV[TOKEN]); at.button[0].click().run(); self.assertFalse(at.exception); self.assertEqual(len(at.metric),1)
            at.button[0].click().run(); self.assertFalse(at.exception); self.assertEqual(len(at.metric),0)
