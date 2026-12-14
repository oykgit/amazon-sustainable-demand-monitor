import os, unittest, datetime as dt, json, ast
from pathlib import Path
from unittest.mock import patch, Mock
from contextlib import nullcontext
from phase50f_streamlit import configured, allowed, load_model, render_workspace, ENABLE, TOKEN, ROOT
ENV={ENABLE:'true',TOKEN:'a'*40}
class Fake:
    def __init__(self, candidate=''): self.candidate=candidate; self.calls=[]
    def __getattr__(self,name):
        def method(*a,**kw):
            self.calls.append((name,a,kw))
            if name=='text_input': return self.candidate
            if name=='columns': return [self]*a[0]
            if name=='expander': return nullcontext()
            if name=='selectbox': return 500
        return method
class Tests(unittest.TestCase):
    def test_default_disabled(self): self.assertFalse(configured({}))
    def test_short_token(self): self.assertFalse(configured({ENABLE:'true',TOKEN:'short'}))
    def test_exact_enable(self): self.assertFalse(configured({**ENV,ENABLE:'TRUE'}))
    def test_correct_token(self): self.assertTrue(allowed('a'*40,ENV))
    def test_wrong_token(self): self.assertFalse(allowed('b'*40,ENV))
    def test_disabled_no_load(self):
        loader=Mock(); render_workspace(Fake(),{},loader); loader.assert_not_called()
    def test_denied_no_load(self):
        loader=Mock(); render_workspace(Fake('wrong'),ENV,loader); loader.assert_not_called()
    def test_model(self):
        r=load_model(ROOT,dt.date(2026,12,14)); self.assertEqual(len(r['products']),4); self.assertEqual(len(r['notification_previews']),7); self.assertEqual(r['actionable_opportunities'],0); self.assertFalse(r['production_ready']); self.assertNotIn('legacy_demo',r)
        self.assertTrue(all(q['current_date_validity']=='EXPIRED' for p in r['products'] for q in p['sourcing']['quotes']))
    def test_no_write_or_network(self):
        with patch('sqlite3.connect',side_effect=AssertionError), patch('socket.create_connection',side_effect=AssertionError): load_model(ROOT,dt.date(2026,12,14))
    def test_authorized_render(self):
        f=Fake('a'*40); render_workspace(f,ENV,lambda:load_model(ROOT,dt.date(2026,12,14))); downloads=[a for n,a,k in f.calls if n=='download_button']; self.assertEqual(len(downloads),1); self.assertEqual(json.loads(downloads[0][1])['verified_live_opportunities'],0); self.assertNotIn(ENV[TOKEN],downloads[0][1])
    def test_loader_error_redacted(self):
        f=Fake('a'*40); render_workspace(f,ENV,Mock(side_effect=RuntimeError('sensitive'))); self.assertTrue(any(n=='error' for n,a,k in f.calls)); self.assertNotIn('sensitive',str(f.calls))
    def test_app_syntax_and_navigation(self):
        src=(ROOT/'app.py').read_text(); ast.parse(src); self.assertEqual(src.count("key='phase50f_native_nav'"),1); self.assertIn('len(ALL_WORKSPACES) == 24',src); self.assertIn('render_workspace(st)',src)

@unittest.skipUnless(os.environ.get('PHASE50F_STREAMLIT_RUNTIME_TEST')=='1','Hosted Streamlit runtime test')
class RuntimeTests(unittest.TestCase):
    def test_native_streamlit(self):
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ, ENV):
            at=AppTest.from_string('import streamlit as st\nfrom phase50f_streamlit import render_workspace\nrender_workspace(st)',default_timeout=30).run()
            self.assertFalse(at.exception); self.assertEqual(len(at.metric),0)
            at.text_input[0].set_value('b'*40).run(); self.assertFalse(at.exception); self.assertEqual(len(at.metric),0)
            at.text_input[0].set_value('a'*40).run(); self.assertFalse(at.exception); self.assertEqual(len(at.metric),7)
            at.text_input[0].set_value('').run(); self.assertFalse(at.exception); self.assertEqual(len(at.metric),0)

if __name__=='__main__': unittest.main()
