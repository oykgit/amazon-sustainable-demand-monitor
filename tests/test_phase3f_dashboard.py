import ast
from pathlib import Path
import pytest
from phase3f_dashboard import build_preview, render_preview


def test_counts():
    r=build_preview()
    assert len(r['rows'])==3
    assert set(r['counts'].values())=={1}
    assert r['verified_opportunities']==0


def test_safety():
    r=build_preview()
    assert r['mode']=='SYNTHETIC_OFFLINE_ONLY'
    assert r['production_database_writes']==r['browse_requests']==0
    assert not any(r[k] for k in ('purchase_recommendation','browse_collection_authorized','post_activation_authorized'))
    assert all(not x['Verified identity'] and not x['Verified demand'] for x in r['rows'])


def test_evidence():
    a,b,c=build_preview()['rows']
    assert a['Asking + shipping (scenario)']=='14.50'
    assert a['EUR subtotal (illustrative)']=='17.40'
    assert b['Missing attributes']=='GTIN_UNKNOWN'
    assert c['Conflicts']=='PACK_CONFLICT'


def test_repeatable():
    assert build_preview()==build_preview()


def test_app_integration():
    tree=ast.parse(Path('app.py').read_text())
    assert any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='render_preview' for n in ast.walk(tree))


def test_streamlit_preview():
    pytest.importorskip('streamlit')
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string('import streamlit as st\nfrom phase3f_dashboard import render_preview\nrender_preview(st)').run()
    assert not app.exception
    assert len(app.dataframe)==1
    assert len(app.dataframe[0].value)==3
    app.selectbox[0].select('REJECT_CONFLICT').run()
    assert not app.exception
    assert len(app.dataframe[0].value)==1
