from datetime import date
import pytest
from phase32a_quality import fixture
from phase32b_rank import analyse, demo
END=date(2026,11,28)
def run(rows, **kw):
    return analyse(rows,market=kw.pop('market','UK'),asin='B000TEST01',as_of=END,**kw)
@pytest.mark.parametrize('name,trend,status',[('stable','STABLE','RELATIVE_INDICATOR_READY'),('improving','IMPROVING','RELATIVE_INDICATOR_READY'),('deteriorating','DETERIORATING','RELATIVE_INDICATOR_READY'),('spike','STABLE','REVIEW_VOLATILITY_OR_EXTREMES'),('sparse',None,'INSUFFICIENT_EVIDENCE')])
def test_demo(name,trend,status):
    r=demo()['cases'][name]; assert r['trend']==trend and r['status']==status
@pytest.mark.parametrize('months',[12,24])
def test_window(months):
    r=run(fixture(END,months),months=months); assert len(r['monthly'])==months; assert all(x['median_rank']==1000 and x['observation_days']==10 for x in r['monthly'])
def test_duplicate():
    rows=fixture(END); assert run(rows)==run(rows+[rows[1]])
@pytest.mark.parametrize('bad',[0,-1,True,1.5,'100'])
def test_invalid_rank(bad):
    rows=fixture(END); rows[1]['value']=bad; assert run(rows)['status']=='INSUFFICIENT_EVIDENCE'
def test_category():
    rows=fixture(END); rows[1]['rank_category']='different'; assert run(rows)['status']=='INSUFFICIENT_EVIDENCE'
def test_conflict():
    rows=fixture(END); assert run(rows+[dict(rows[1],value=123)])['status']=='INSUFFICIENT_EVIDENCE'
def test_safety():
    for r in demo()['cases'].values():
        for k in ('category_calibrated','demand_verified','sales_volume_verified','provider_origin_authenticated','profitability_verified','live_authorized','purchases_enabled','network_requests','paid_calls','database_writes','verified_opportunities'): assert not r[k]
def test_no_cross_market():
    assert run(fixture(END,market='IE'))['status']=='INSUFFICIENT_EVIDENCE'
def test_repeatable(): assert demo()==demo()
def test_volatile():
    rows=fixture(END); months=sorted({r['date'][:7] for r in rows})
    for r in rows:
        if r['kind']=='SALES_RANK': r['value']=1000 if months.index(r['date'][:7])%2 else 2000
    assert run(rows)['status']=='REVIEW_VOLATILITY_OR_EXTREMES'
