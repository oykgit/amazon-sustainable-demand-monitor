import pytest
from phase33a_competition import assess, fixture, demo

def run(rows=None, **kw):
    args=dict(market='UK',domain='amazon.co.uk',currency='GBP',engine='FBA_LAUNCH',query='fixture product',observed_at='2026-11-29T06:00:00Z',as_of='2026-11-29T07:00:00Z'); args.update(kw)
    return assess([fixture(i) for i in range(1,19)] if rows is None else rows,**args)

def test_top15():
    r=run(); assert r['status']=='SYNTHETIC_STRUCTURE_READY' and [x['position'] for x in r['listings']]==list(range(1,16))
def test_sponsored_duplicate():
    r=demo()['cases']['mixed_ie']; assert r['selected_count']==15 and r['sponsored_positions']==1 and r['repeated_organic_asins']==1
@pytest.mark.parametrize('case,reason',[('missing','MISSING_COMPETITION_FIELDS'),('sparse','INSUFFICIENT_ORGANIC_LISTINGS'),('stale','STALE_SNAPSHOT'),('conflict','INVALID_OR_CONFLICTING_EVIDENCE')])
def test_review(case,reason):
    r=demo()['cases'][case]; assert r['status']=='REVIEW_REQUIRED' and reason in r['reasons']
@pytest.mark.parametrize('kw',[dict(provider='keepa'),dict(currency='EUR'),dict(engine='OTHER'),dict(observed_at='2026-11-30T00:00:00Z'),dict(query='')])
def test_envelope(kw):
    with pytest.raises(ValueError): run(**kw)
@pytest.mark.parametrize('changes',[dict(position=True),dict(asin='bad'),dict(parent_asin='B000000001'),dict(seller_ref='email@example.com'),dict(price='0'),dict(rating='5.1'),dict(review_count=True),dict(monthly_units=None),dict(amazon_retail=True),dict(placement='OTHER')])
def test_invalid(changes):
    r=run([fixture(1,**changes)] if 'position' not in changes else [dict(fixture(1),**changes)]); assert r['invalid'] and r['status']=='REVIEW_REQUIRED'
def test_parent_and_seller():
    rows=[fixture(i,parent_asin='B999999999',seller_ref='FIX-SAME') for i in range(1,16)]; r=run(rows); assert r['explicit_parent_groups']=={'B999999999':15} and r['known_unique_seller_refs']==1

def test_exact_duplicate():
    rows=[fixture(i) for i in range(1,16)]; r=run(rows+[rows[0]]); assert r['duplicate_rows']==1 and r['selected_count']==15

def test_conflicting_asin():
    rows=[fixture(i) for i in range(1,17)]; rows[-1]=dict(rows[0],position=16,price='30.00'); r=run(rows); assert r['conflicting_asins']==[rows[0]['asin']] and r['selected_count']==14

def test_unknown_placement():
    r=run([fixture(1,placement='UNKNOWN')]+[fixture(i) for i in range(2,18)]); assert 'UNKNOWN_PLACEMENT' in r['reasons']
def test_gap():
    assert 'POSITION_GAPS' in run([fixture(i) for i in range(2,18)])['reasons']
def test_safety():
    for r in demo()['cases'].values():
        assert all(r[k] is False for k in ('competition_verified','monthly_sales_verified','live_authorized','purchases_enabled','provider_origin_authenticated'))
        assert all(r[k]==0 for k in ('network_requests','paid_calls','database_writes','verified_opportunities'))
def test_repeatable(): assert demo()==demo()
