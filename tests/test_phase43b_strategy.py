import pytest
from copy import deepcopy
import phase43b_strategy as b

@pytest.mark.parametrize('market',['UK','IE'])
@pytest.mark.parametrize('winner',b.STRATEGIES)
def test_each_model_can_win(market,winner):
    r=b.compare(*b.fixture(market,winner),as_of=b.AS_OF)
    assert len(r['alternatives'])==6
    assert r['offline_preference']['strategy']==winner
    assert r['offline_preference']['method']=='FBA'
    assert r['commercial_outcome']=='DEFER' and r['purchase_quantity']==0
    assert not r['commercial_recommendation_allowed']
    assert all(not x['commercial_recommendation_allowed'] for x in r['alternatives'])

@pytest.mark.parametrize('pair',b.PAIRS)
@pytest.mark.parametrize('change,reason',[
    ({'months':11},'INSUFFICIENT_HISTORY'),({'kind':'VERIFIED'},'REAL_EVIDENCE_NOT_AUTHENTICATED'),
    ({'observed_on':'2026-10-01'},'STALE_OR_FUTURE_CLAIM'),({'observed_on':'2026-12-12'},'STALE_OR_FUTURE_CLAIM'),
    ({'market':'IE'},'CLAIM_SCOPE_MISMATCH'),({'product_id':'wrong'},'CLAIM_SCOPE_MISMATCH'),
    ({'finance':None},'FINANCIAL_EVIDENCE_MISSING'),({'sustained':None},'DEMAND_UNVERIFIED'),
    ({'demand_scope':'UNSCOPED'},'INVALID_DEMAND_SCOPE'),({'checks':{}},None)])
def test_missing_or_invalid_evidence(pair,change,reason):
    m,r,t,e,c=b.fixture(); c[pair].update(change)
    out=b.compare(m,r,t,e,c,as_of=b.AS_OF)
    row=out['alternatives'][b.PAIRS.index(pair)]
    assert row['decision']=='DEFER' and out['offline_preference'] is None
    if reason: assert reason in row['reasons']

@pytest.mark.parametrize('pair',b.PAIRS)
@pytest.mark.parametrize('change,reason',[
    ({'peak_cash':'600.01'},'CAPITAL_LIMIT'),({'downside_profit':'0'},'NONPOSITIVE_SCENARIO_PROFIT'),
    ({'quantity':24},'BELOW_MOQ'),({'base_profit':'-1','downside_profit':'-2'},'NONPOSITIVE_SCENARIO_PROFIT')])
def test_financial_rejection(pair,change,reason):
    m,r,t,e,c=b.fixture(); c[pair]['finance'].update(change)
    out=b.compare(m,r,t,e,c,as_of=b.AS_OF)
    row=out['alternatives'][b.PAIRS.index(pair)]
    assert row['decision']==('DEFER' if reason=='CAPITAL_LIMIT' else 'REJECT') and reason in row['reasons']

@pytest.mark.parametrize('pair',b.PAIRS)
@pytest.mark.parametrize('change',[{'peak_cash':'NaN'},{'peak_cash':True},{'peak_cash':'0'}, {'downside_profit':'121'}, {'currency':'GBP'}, {'horizon_days':30}, {'quantity':True}])
def test_invalid_finance(pair,change):
    m,r,t,e,c=b.fixture(); c[pair]['finance'].update(change)
    out=b.compare(m,r,t,e,c,as_of=b.AS_OF)
    assert out['alternatives'][b.PAIRS.index(pair)]['decision']=='DEFER'
    assert out['offline_preference'] is None

@pytest.mark.parametrize('strategy',b.STRATEGIES)
def test_ingestible_or_unknown_target_blocks(strategy):
    m,r,t,e,c=b.fixture(); e[t[strategy]][0].update(category='FOOD',intended_ingestion=True)
    out=b.compare(m,r,t,e,c,as_of=b.AS_OF)
    assert all(x['decision']=='REJECT' for x in out['alternatives'] if x['scope']['strategy']==strategy)
    e[t[strategy]][0].update(category='UNKNOWN',intended_ingestion=None)
    assert b.compare(m,r,t,e,c,as_of=b.AS_OF)['offline_preference'] is None

@pytest.mark.parametrize('strategy',b.STRATEGIES)
def test_strategy_specific_gates(strategy):
    m,r,t,e,c=b.fixture()
    for key in b.SPECIFIC[strategy]:
        data=deepcopy(c); data[strategy,'FBA']['checks'][key]=False
        out=b.compare(m,r,t,e,data,as_of=b.AS_OF)
        assert out['alternatives'][b.PAIRS.index((strategy,'FBA'))]['decision']=='REJECT'

def test_reference_classification_does_not_transfer():
    m,r,t,e,c=b.fixture(); e[t['GENERIC']]=e[r]
    assert b.compare(m,r,t,e,c,as_of=b.AS_OF)['offline_preference'] is None

def test_reference_demand_not_exact_new_product():
    m,r,t,e,c=b.fixture(); c['PRIVATE_LABEL','FBA']['demand_scope']='EXACT_PRODUCT'
    assert b.compare(m,r,t,e,c,as_of=b.AS_OF)['offline_preference'] is None

def test_distinct_identities():
    m,r,t,e,c=b.fixture(); t['PRIVATE_LABEL']=r
    with pytest.raises(ValueError): b.compare(m,r,t,e,c,as_of=b.AS_OF)

@pytest.mark.parametrize('market',['US','DE','FR','ES','IT'])
def test_disabled_market(market):
    assert b.compare(*b.fixture(market),as_of=b.AS_OF)['offline_preference'] is None

def test_fbm_can_win():
    m,r,t,e,c=b.fixture(); c['GENERIC','FBM']['finance']['downside_profit']='100'
    assert b.compare(m,r,t,e,c,as_of=b.AS_OF)['offline_preference']['method']=='FBM'

def test_budget_and_reserve():
    m,r,t,e,c=b.fixture(); c['GENERIC','FBA']['finance']['peak_cash']='400'
    out=b.compare(m,r,t,e,c,as_of=b.AS_OF,budget=500,reserve=30)
    assert out['alternatives'][2]['decision']=='DEFER'

def test_all_reject():
    m,r,t,e,c=b.fixture()
    for x in c.values(): x['finance']['downside_profit']='0'
    assert b.compare(m,r,t,e,c,as_of=b.AS_OF)['commercial_outcome']=='REJECT'

def test_tie():
    m,r,t,e,c=b.fixture()
    for x in c.values(): x['finance'].update(peak_cash='350',downside_profit='20')
    assert b.compare(m,r,t,e,c,as_of=b.AS_OF)['reason']=='TIED_ALTERNATIVES'

def test_missing_alternative():
    m,r,t,e,c=b.fixture(); del c[b.PAIRS[0]]
    assert b.compare(m,r,t,e,c,as_of=b.AS_OF)['reason']=='UNRESOLVED_ALTERNATIVES'

def test_report():
    r=b.report(); assert r['counts']=={'OFFLINE_PREFERENCE':6,'DEFER':4,'REJECT':1}
    assert len(r['legacy_rows'])==9 and all(x['status']=='WITHHELD' for x in r['legacy_rows'])
    assert r['verified_opportunities']==0 and not r['purchases_enabled']


def test_excluded_reference_blocks_all():
    m,r,t,e,c=b.fixture(); e[r][0].update(category='FOOD',intended_ingestion=True)
    out=b.compare(m,r,t,e,c,as_of=b.AS_OF)
    assert out['comparison_status']=='REJECT' and all(x['decision']=='REJECT' for x in out['alternatives'])

def test_known_unaffordability_does_not_block_affordable_model():
    m,r,t,e,c=b.fixture()
    for method in b.METHODS: c['PRIVATE_LABEL',method]['finance']['peak_cash']='1000'
    out=b.compare(m,r,t,e,c,as_of=b.AS_OF)
    assert out['offline_preference']['strategy']=='GENERIC'
    assert all(x['decision']=='DEFER' for x in out['alternatives'] if x['scope']['strategy']=='PRIVATE_LABEL')

def test_all_unaffordable_deferred():
    m,r,t,e,c=b.fixture()
    for x in c.values(): x['finance']['peak_cash']='1000'
    assert b.compare(m,r,t,e,c,as_of=b.AS_OF)['reason']=='NO_AFFORDABLE_ALTERNATIVE'
