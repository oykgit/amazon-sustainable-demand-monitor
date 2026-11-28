import pytest
from phase31f_matching import evaluate, fixtures, demo, AS_OF

def test_demo():
    r=demo(); assert r['counts']==dict(SCREENING_CANDIDATE=1,REJECT_CONFLICT=1,REVIEW_REQUIRED=1,NON_POSITIVE_SPREAD=1); assert r['duplicates_removed']==1; assert r['results'][0]['pre_fee_same_currency_spread']=='6.00'

@pytest.mark.parametrize('change,reason',[({'pack_count':2},'PACK_CONFLICT'),({'brand':'Other'},'BRAND_CONFLICT'),({'model':'Other'},'MODEL_CONFLICT'),({'variant':'Other'},'VARIANT_CONFLICT'),({'gtin':None},'GTIN_UNKNOWN'),({'condition':'USED'},'CONDITION_CONFLICT'),({'shipping_quote':None},'SOURCE_COST_UNKNOWN'),({'availability':'OUT_OF_STOCK'},'SOURCE_NOT_ELIGIBLE'),({'buying_option':'AUCTION'},'SOURCE_NOT_ELIGIBLE'),({'observed_at':'2026-11-25T12:00:00Z'},'SOURCE_STALE')])
def test_source(change,reason):
    s,o,h=fixtures(); r=evaluate([dict(s[0],**change)],o,h,as_of=AS_OF)['results'][0]; assert reason in r['reasons']; assert r['pre_fee_same_currency_spread'] is None

def test_history_missing():
    s,o,h=fixtures(); r=evaluate(s[:1],o,h[:-1],as_of=AS_OF)['results'][0]; assert 'HISTORY_INCOMPLETE_OR_CONFLICTED' in r['reasons']

def test_history_wrong_asin():
    s,o,h=fixtures(); r=evaluate(s[:1],o,[dict(x,asin='B000TEST02') for x in h],as_of=AS_OF)['results'][0]; assert not r['history_observed_months']; assert r['status']=='REVIEW_REQUIRED'

def test_invalid_newer_offer():
    s,o,h=fixtures(); r=evaluate(s[:1],o+[dict(o[0],currency='EUR',observed_at=AS_OF)],h,as_of=AS_OF); assert r['target_batch_quarantined']; assert 'TARGET_BATCH_QUARANTINED' in r['results'][0]['reasons']

def test_conflicting_source():
    s,o,h=fixtures(); r=evaluate([s[0],dict(s[0],pack_count=2)],o,h,as_of=AS_OF); assert r['source_conflicts']==1; assert r['results'][0]['status']=='REVIEW_REQUIRED'

def test_cross_border():
    s,o,h=fixtures(); r=evaluate([dict(s[0],marketplace='IE',price={'currency':'EUR','value':'12'},shipping_quote={'currency':'EUR','value':'2'})],o,h,as_of=AS_OF,gbp_to_eur='1.2')['results'][0]; assert r['status']=='REVIEW_REQUIRED'; assert r['pre_fee_same_currency_spread'] is None

@pytest.mark.parametrize('fx',['0','NaN','-1',1.2])
def test_invalid_fx(fx):
    with pytest.raises(ValueError): evaluate(*fixtures(),as_of=AS_OF,gbp_to_eur=fx)

def test_safety():
    r=demo(); assert all(r[k]==0 for k in ('network_requests','paid_calls','database_writes','verified_opportunities')); assert not r['live_authorized'] and not r['purchases_enabled']; assert 'FIX-SOURCE' not in str(r)
