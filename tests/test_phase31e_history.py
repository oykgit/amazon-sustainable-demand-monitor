from datetime import date
import pytest
from phase31e_history import analyse, demo, month_keys, token_plan, keepa_fixture
D=date(2026,11,28)
def row(**kw):
    return dict(dict(market='UK',asin='B000TEST01',date='2026-10-15',kind='PRICE',series='NEW',value='20.00',currency='GBP'),**kw)
def test_demo():
    r=demo(); assert r['input_count']==50 and r['invalid_count']==1 and r['duplicates_removed']==1
    assert len(r['series'])==4 and all(s['observed_months']==12 for s in r['series'])
    assert not r['demand_verified'] and r['paid_calls']==0
@pytest.mark.parametrize('months',[12,24])
def test_window(months):
    k=month_keys(D,months); assert len(k)==months and k[-1]=='2026-10'
@pytest.mark.parametrize('v',[0,-1,'NaN','Infinity',True,'1.001',None,1000001])
def test_bad_price(v): assert analyse([row(value=v)],as_of=D)['invalid_count']==1
@pytest.mark.parametrize('kw',[{'currency':'EUR'},{'market':'XX'},{'date':'2026-12-01'},{'asin':'bad'},{'series':'RANK'},{'kind':'WRONG'},{'date':'bad'}])
def test_invalid(kw): assert analyse([row(**kw)],as_of=D)['invalid_count']==1
def test_duplicate_conflict():
    r=analyse([row(),row(),row(value='21'),row()],as_of=D); assert r['duplicates_removed']==1 and r['conflicting_dates']==1 and r['series'][0]['observations']==0
def test_gap():
    r=analyse([row()],as_of=D,months=24); assert len(r['series'][0]['missing_months'])==23
@pytest.mark.parametrize('market',['UK','IE'])
@pytest.mark.parametrize('engine',['RESELLING','FBA_LAUNCH'])
@pytest.mark.parametrize('requested,budget',[(1,2),(3,2),(0,0)])
def test_budget(market,engine,requested,budget):
    p=token_plan(market,engine,requested,budget); assert p['within_budget']==(requested<=budget) and p['authorized_tokens']==0
def test_keepa():
    from keepa_normalizer import EPOCH
    from datetime import datetime, timezone
    t=int((datetime(2026,10,15,tzinfo=timezone.utc)-EPOCH).total_seconds()/60)
    r=keepa_fixture({'asin':'B000TEST01','csv':[[t,2000],[t,2200],None,[t,100]]},'B000TEST01',as_of=D)
    assert len(r['series'])==3 and not r['provider_origin_authenticated']
def test_market_separation():
    r=analyse([row(),row(market='IE',currency='EUR')],as_of=D); assert len(r['series'])==2
