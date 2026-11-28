from datetime import date
import pytest
from phase32a_quality import assess, fixture, demo
END=date(2026,11,28)
def run(rows,**kw): return assess(rows,**dict(market='UK',asin='B000TEST01',as_of=END,**kw))
def test_demo():
    d=demo()['cases']; assert d['dense_12']['quality_status']=='STRUCTURAL_QUALITY_PASS'; assert d['sparse_12']['quality_status']=='INSUFFICIENT_EVIDENCE'; assert d['dense_24']['quality_status']=='STRUCTURAL_QUALITY_PASS'
@pytest.mark.parametrize('months',[12,24])
@pytest.mark.parametrize('dense',[True,False])
def test_density(months,dense):
    r=run(fixture(END,months,dense),months=months); assert r['quality_score']==(100 if dense else 0); assert all(x['dense_months']==(months if dense else 0) for x in r['series'])
def test_empty(): assert run([])['quality_status']=='INSUFFICIENT_EVIDENCE'
def test_duplicate():
    rows=fixture(END); r=run(rows+[rows[0]]); assert r['duplicates_removed']==1 and r['quality_status']=='STRUCTURAL_QUALITY_PASS'
def test_conflict():
    rows=fixture(END); r=run(rows+[dict(rows[0],value='21')]); assert r['conflicting_days']==1 and r['quality_status']=='INSUFFICIENT_EVIDENCE'
@pytest.mark.parametrize('change',[{'currency':'EUR'},{'date':'2027-01-01'},{'value':'NaN'},{'asin':'B000TEST02'},{'market':'IE'},{'series':'RANK'},{'extra':'secret'}])
def test_invalid(change):
    rows=fixture(END); r=run(rows+[dict(rows[0],**change)]); assert r['invalid_count']==1 and r['quality_status']=='INSUFFICIENT_EVIDENCE'
def test_unknown():
    rows=[dict(r,value='UNKNOWN') if r['kind']=='AVAILABILITY' else r for r in fixture(END)]; r=run(rows); assert r['series'][3]['usable_days']==0 and r['quality_status']=='INSUFFICIENT_EVIDENCE'
def test_category_missing():
    rows=fixture(END); [r.pop('rank_category',None) for r in rows]; assert 'RANK_CATEGORY_UNRESOLVED' in run(rows)['series'][1]['reasons']
def test_category_change():
    rows=fixture(END); rows[1]['rank_category']='other'; assert 'RANK_CATEGORY_UNRESOLVED' in run(rows)['series'][1]['reasons']
def test_gap():
    rows=[r for r in fixture(END) if not ('2026-03-10'<=r['date']<='2026-04-04')]; assert 'LONG_GAP' in run(rows)['series'][0]['reasons']
def test_stale():
    rows=[r for r in fixture(END) if r['date']<'2026-10-01']; assert 'STALE_OR_MISSING' in run(rows)['series'][0]['reasons']
def test_outside():
    rows=fixture(END); assert run(rows+[dict(rows[0],date='2026-11-01')])['outside_window']==1
@pytest.mark.parametrize('engine',['RESELLING','FBA_LAUNCH'])
def test_safety(engine):
    r=run(fixture(END),engine=engine); assert not any(r[k] for k in ('provider_origin_authenticated','continuous_coverage_verified','demand_verified','sales_volume_verified','live_authorized','purchases_enabled','network_requests','paid_calls','database_writes','verified_opportunities'))
def test_no_retail_substitute():
    rows=[dict(r,series='AMAZON') if r['kind']=='PRICE' else r for r in fixture(END)]; assert run(rows)['series'][0]['usable_days']==0
def test_unknown_kind():
    rows=fixture(END); assert run(rows+[dict(rows[0],kind='UNSUPPORTED',series=None,currency=None)])['invalid_count']==1
