from datetime import date
import pytest
from phase32a_quality import fixture
from phase32c_sustained import screen, demo
END=date(2026,11,28)
@pytest.mark.parametrize('name,status',[('stable','SYNTHETIC_SCREENING_CANDIDATE'),('improving','REVIEW_REQUIRED'),('weak','REJECT_PERSISTENT_WEAKNESS'),('declining','REJECT_DETERIORATING'),('spike','REVIEW_REQUIRED'),('intermittent','REVIEW_REQUIRED'),('sparse','INSUFFICIENT_EVIDENCE'),('uncalibrated','REVIEW_REQUIRED')])
def test_demo(name,status): assert demo()['cases'][name]['status']==status

def run(values,market='UK',engine='RESELLING',source='synthetic',category='fixture_category'):
    rows=fixture(END,12,True,market); mapping=dict(zip(sorted({r['date'][:7] for r in rows}),values))
    for r in rows:
        if r['kind']=='SALES_RANK': r.update(value=mapping[r['date'][:7]],rank_category=category)
    return screen(rows,market=market,asin='B000TEST01',as_of=END,engine=engine,source=source)

@pytest.mark.parametrize('market,engine,limit',[('UK','RESELLING',5000),('IE','RESELLING',4500),('UK','FBA_LAUNCH',4000),('IE','FBA_LAUNCH',3500)])
def test_benchmark(market,engine,limit):
    r=run([limit]*12,market,engine); assert r['benchmark']==limit and r['screening_candidate']
    assert run([limit+1]*12,market,engine)['status']=='REJECT_PERSISTENT_WEAKNESS'

def test_unknown_category(): assert run([3000]*12,category='unknown')['reasons']==['NO_CALIBRATED_CATEGORY_BENCHMARK']
def test_ten_separated():
    r=run([3000,6000,3000,3000,6000]+[3000]*7); assert r['screening_candidate'] and r['qualifying_months']==10

def test_recent_weakness():
    r=run([3000]*11+[6000]); assert 'RECENT_WEAKNESS' in r['reasons']
def test_no_nine():
    r=run([6000,3000,6000,3000,6000]+[3000]*7); assert not r['screening_candidate']
def test_safety():
    for r in demo()['cases'].values():
        for k in ('category_calibrated','demand_verified','sales_volume_verified','provider_origin_authenticated','profitability_verified','live_authorized','purchases_enabled','network_requests','paid_calls','database_writes','verified_opportunities'): assert not r[k]
def test_repeatable(): assert demo()==demo()
def test_conflict():
    rows=fixture(END); rows.append(dict(rows[1],value=123)); assert screen(rows,market='UK',asin='B000TEST01',as_of=END)['status']=='INSUFFICIENT_EVIDENCE'
