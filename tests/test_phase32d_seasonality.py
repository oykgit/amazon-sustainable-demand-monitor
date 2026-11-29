from datetime import date
import pytest
from phase32a_quality import fixture
from phase32d_seasonality import assess_seasonality, demo
END=date(2026,11,28)

@pytest.fixture(scope='module')
def cases(): return demo()['cases']

@pytest.mark.parametrize('name,status',[('stable','SYNTHETIC_24_MONTH_SCREENING_CANDIDATE'),('seasonal','REVIEW_RECURRING_SEASONALITY'),('temporary','REVIEW_NON_RECURRING_PEAKS'),('declining','REJECT_LONG_TERM_DETERIORATION'),('improving','SYNTHETIC_24_MONTH_SCREENING_CANDIDATE'),('weak','REVIEW_OR_REJECT_UPSTREAM'),('sparse','INSUFFICIENT_24_MONTH_EVIDENCE'),('uncalibrated','REVIEW_UNCALIBRATED')])
def test_cases(cases,name,status): assert cases[name]['status']==status

def run(values,market='UK',engine='RESELLING',source='synthetic'):
    rows=fixture(END,24,True,market); mapping=dict(zip(sorted({r['date'][:7] for r in rows}),values))
    for r in rows:
        if r['kind']=='SALES_RANK': r['value']=mapping[r['date'][:7]]
    return assess_seasonality(rows,market=market,asin='B000TEST01',as_of=END,engine=engine,source=source)

def test_aligned_peaks(cases): assert cases['seasonal']['recurring_peak_months']==['11','12']
def test_shifted_peaks(): assert run([1000]*2+[6000]*10+[6000]*6+[1000]*2+[6000]*4)['pattern']=='NON_RECURRING_PEAKS'
def test_peak_proxy(cases): assert cases['seasonal']['peak_proxy_share_by_year']==[58.33,58.33]
def test_off_peak(cases): assert cases['seasonal']['off_peak_qualifying_months_by_year']==[0,0]
def test_yoy(cases): assert cases['declining']['year_on_year_rank_change_pct']==200 and cases['improving']['year_on_year_rank_change_pct']==-25
def test_paired(cases): assert cases['declining']['paired_month_change_pct']==[200]*12
def test_prior_weakness(): assert not run([6000]*12+[3000]*12)['screening_candidate']
def test_recent_weakness(): assert not run([3000]*23+[6000])['screening_candidate']
def test_twelve_only(): assert assess_seasonality(fixture(END,12),market='UK',asin='B000TEST01',as_of=END)['status']=='INSUFFICIENT_24_MONTH_EVIDENCE'
def test_conflict():
    rows=fixture(END,24); rows.append(dict(rows[1],value=123)); assert assess_seasonality(rows,market='UK',asin='B000TEST01',as_of=END)['status']=='INSUFFICIENT_24_MONTH_EVIDENCE'
@pytest.mark.parametrize('market,engine,limit',[('UK','RESELLING',5000),('IE','RESELLING',4500),('UK','FBA_LAUNCH',4000),('IE','FBA_LAUNCH',3500)])
def test_limits(market,engine,limit): assert run([limit]*24,market,engine)['screening_candidate'] and not run([limit+1]*24,market,engine)['screening_candidate']
def test_safety(cases):
    for r in cases.values():
        for k in ('category_calibrated','demand_verified','sales_volume_verified','provider_origin_authenticated','profitability_verified','live_authorized','purchases_enabled','network_requests','paid_calls','database_writes','verified_opportunities','seasonality_verified'): assert not r[k]
def test_repeatable(): assert demo()==demo()
