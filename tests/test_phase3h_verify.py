import phase3h_verify as h


def test_consolidation():
    report=h.verify()
    assert report['status']=='PASS'
    assert len(report['checks'])==15
    assert all(report['checks'].values())
    assert report['production_ready'] is False


def test_activation_regression(monkeypatch):
    original=h.browse_demo
    monkeypatch.setattr(h,'browse_demo',lambda:dict(original(),browse_collection_authorized=True))
    report=h.verify()
    assert report['status']=='FAIL'
    assert report['checks']['phase_2_activation_closed'] is False
    assert report['browse_collection_authorized'] is False


def test_pipeline_regression(monkeypatch):
    original=h.run_rehearsal
    monkeypatch.setattr(h,'run_rehearsal',lambda **kw:dict(original(**kw),history_count=0))
    assert h.verify()['checks']['collection_fixture'] is False
