import pytest
from phase3g_collection import run_rehearsal


def test_pipeline():
    r=run_rehearsal()
    assert r['status']=='COMPLETE' and r['markets_completed']==2
    assert r['counts']==dict(STRUCTURED_MATCH_CANDIDATE=2,REVIEW_REQUIRED=2,REJECT_CONFLICT=2)
    assert r['fixture_observations']==r['history_count']==r['duplicate_insertions_prevented']==6
    assert r['simulated_attempts']==2 and r['simulated_retries']==0


def test_simulated_retry():
    r=run_rehearsal(simulate_retry=True)
    assert r['status']=='COMPLETE' and r['simulated_attempts']==4 and r['simulated_retries']==2
    assert [a['status'] for a in r['audit']]==['RATE_LIMITED','RESPONSE_REVIEW_REQUIRED']*2


def test_budget_exhaustion():
    r=run_rehearsal(attempt_budget=1)
    assert r['status']=='INCOMPLETE' and r['markets_completed']==1 and r['simulated_attempts']==1
    assert r['fixture_observations']==3


def test_retry_exhaustion():
    r=run_rehearsal(simulate_retry=True,max_attempts=1)
    assert r['status']=='INCOMPLETE' and r['fixture_observations']==0


@pytest.mark.parametrize('kwargs',[{'attempt_budget':0},{'attempt_budget':21},{'attempt_budget':True},{'max_attempts':0},{'max_attempts':4},{'simulate_retry':'yes'}])
def test_policy(kwargs):
    with pytest.raises(ValueError): run_rehearsal(**kwargs)


def test_production_flags(monkeypatch):
    monkeypatch.setenv('DATABASE_URL','invalid')
    monkeypatch.setenv('EBAY_CLIENT_SECRET','not-a-real-secret')
    r=run_rehearsal()
    assert r['browse_requests']==r['production_database_writes']==r['verified_opportunities']==0
    assert all(r[k] is False for k in ('purchase_recommendation','browse_collection_authorized','post_activation_authorized'))
    assert 'not-a-real-secret' not in str(r)
