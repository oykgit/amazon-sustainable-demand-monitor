import pytest
from phase31d_offers import process, fixture, demo, AS_OF

def run(*rows, **kw): return process(list(rows),as_of=AS_OF,**kw)

def test_demo():
    r=demo(); assert (r['input_count'],r['invalid_count'],r['duplicates_removed'],r['comparable_offers'],r['excluded_count'])==(9,1,1,3,4)
    uk=next(g for g in r['groups'] if g['market']=='UK'); assert (uk['minimum'],uk['median'],uk['maximum'])==('20.00','21.00','22.00'); assert uk['distinct_fixture_sellers']==2
    assert uk['featured_delivered_price']=='20.00'; assert uk['fulfilment_counts']=={'FBA':1,'FBM':1}
    assert r['excluded_reasons']=={'PRICE_ANOMALY':1,'SHIPPING_UNKNOWN':1,'STALE':1,'NOT_IN_STOCK':1}

@pytest.mark.parametrize('value',[None,True,0,20.0,'0','-1','NaN','Infinity','1e3','1.001','10000000',' 20','２０'])
def test_bad_price(value): assert run(fixture(item_price=value))['invalid_count']==1
@pytest.mark.parametrize('value',[False,-1,'-0.01','NaN','1.123',{},'1e1'])
def test_bad_shipping(value): assert run(fixture(shipping=value))['invalid_count']==1
@pytest.mark.parametrize('changes,reason', [({'currency':'EUR'},'MARKET_CONTEXT_MISMATCH'),({'domain':'amazon.ie'},'MARKET_CONTEXT_MISMATCH'),({'availability':[]},'INVALID_AVAILABILITY'),({'condition':'old'},'INVALID_CONDITION'),({'fulfilment':'x'},'INVALID_FULFILMENT'),({'featured':1},'INVALID_FEATURED'),({'seller_ref':'real-seller'},'INVALID_FIXTURE_REFERENCE'),({'observed_at':'2026-11-28T13:00:00Z'},'FUTURE_OBSERVATION'),({'observed_at':'2026-02-30T12:00:00Z'},'INVALID_TIMESTAMP'),({'extra':'secret'},'INVALID_ENVELOPE')])
def test_invalid(changes,reason): assert run(fixture(**changes))['invalid_reasons']=={reason:1}
@pytest.mark.parametrize('changes,reason',[({'shipping':None},'SHIPPING_UNKNOWN'),({'condition':'USED'},'CONDITION_NOT_NEW'),({'condition':'UNKNOWN'},'CONDITION_NOT_NEW'),({'fulfilment':'UNKNOWN'},'FULFILMENT_UNKNOWN'),({'availability':'UNKNOWN'},'NOT_IN_STOCK'),({'availability':'OUT_OF_STOCK'},'NOT_IN_STOCK'),({'observed_at':'2026-11-27T11:59:59Z'},'STALE')])
def test_excluded(changes,reason):
    r=run(fixture(**changes)); assert r['excluded_reasons']=={reason:1}; assert r['groups'][0]['minimum'] is None

def test_boundary(): assert run(fixture(observed_at='2026-11-27T12:00:00Z'))['comparable_offers']==1

def test_latest_no_fallback():
    r=run(fixture(),fixture(observed_at='2026-11-28T11:00:00Z',availability='OUT_OF_STOCK')); assert r['comparable_offers']==0; assert r['excluded_reasons']=={'SUPERSEDED':1,'NOT_IN_STOCK':1}

def test_same_time_conflict(): assert run(fixture(),fixture(item_price='21'))['excluded_reasons']=={'OFFER_CONFLICT':2}

def test_seller_conflict(): assert run(fixture(),fixture(seller_ref='FIX-S2',observed_at='2026-11-28T11:00:00Z'))['comparable_offers']==0

def test_featured_conflict(): assert run(fixture(),fixture(offer_ref='FIX-B'))['groups'][0]['featured_status']=='CONFLICT'

def test_distinct_sellers(): assert run(fixture(),fixture(offer_ref='FIX-B',featured=False))['groups'][0]['distinct_fixture_sellers']==1

def test_duplicate(): assert run(fixture(),fixture(item_price='20'))['duplicates_removed']==1

def test_missing_catalogue():
    a=fixture(); a['catalogue']['pack_count']=None; assert run(a)['excluded_reasons']=={'CATALOGUE_NOT_CANDIDATE':1}

def test_catalogue_conflict():
    a=fixture(); b=fixture(offer_ref='FIX-B'); b['catalogue']['pack_count']=2; assert run(a,b)['comparable_offers']==0

def test_gtin_collision():
    a=fixture(); b=fixture(offer_ref='FIX-B'); b['catalogue']['asin']='B000TEST02'; assert run(a,b)['comparable_offers']==0

def test_missing_asin():
    a=fixture(); a['catalogue']['asin']=None; assert run(a)['invalid_reasons']=={'MISSING_ASIN':1}
@pytest.mark.parametrize('provider',['keepa','authorized_feed','amazon_official','dataforseo'])
def test_live_block(provider):
    with pytest.raises(ValueError,match='OFFLINE_ONLY'): run(fixture(),provider=provider)
@pytest.mark.parametrize('engine',['RESELLING','FBA_LAUNCH'])
def test_safety(engine):
    r=run(fixture(),engine=engine); assert r['engine']==engine
    for k in ('network_requests','paid_calls','database_writes','verified_opportunities'): assert r[k]==0
    for k in ('live_authorized','purchases_enabled','profitability_verified','demand_verified'): assert r[k] is False
    assert 'FIX-S1' not in str(r) and 'B000TEST01' not in str(r)

def test_batch_limit():
    with pytest.raises(ValueError,match='INVALID_BATCH'): process([fixture()]*1001,as_of=AS_OF)

def test_empty(): assert run()['groups']==[]
