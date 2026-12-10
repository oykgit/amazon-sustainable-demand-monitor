import pytest
import phase43a_foundation as p

DAY='2026-12-10'
def ev(m='UK',pid='P1',cat='KITCHEN_UTENSIL',ing=False,kind='SYNTHETIC',**kwargs):
    return dict(dict(market=m,product_id=pid,category=cat,intended_ingestion=ing,kind=kind,source='fixture:classification',observed_on=DAY),**kwargs)

@pytest.mark.parametrize('market',p.MARKETS)
@pytest.mark.parametrize('strategy',p.STRATEGIES)
@pytest.mark.parametrize('method',p.METHODS)
@pytest.mark.parametrize('stage',p.STAGES)
def test_ingestible_and_unknown_block_every_lane(market,strategy,method,stage):
    for evidence,expected in [([ev(market,cat='PET_FOOD',ing=True)],'EXCLUDED'),([], 'WITHHELD'),([ev(market,cat='UNKNOWN',ing=None)],'WITHHELD')]:
        r=p.gate(market,strategy,method,'P1',evidence,stage=stage,as_of=DAY)
        assert r['status']==expected and not r['offline_analysis_allowed'] and not r['commercial_recommendation_allowed'] and not r['purchases_enabled']

@pytest.mark.parametrize('category',sorted(p.EXCLUDED))
def test_all_excluded_categories(category):
    assert p.eligibility('UK','P1',[ev(cat=category,ing=False)],as_of=DAY)['status']=='EXCLUDED'

@pytest.mark.parametrize('category',sorted(p.NON_INGESTIBLE))
def test_explicit_synthetic_non_ingestible(category):
    r=p.eligibility('UK','P1',[ev(cat=category)],as_of=DAY)
    assert r['status']=='OFFLINE_ELIGIBLE' and not r['eligible_for_commercial_recommendation'] and not r['compliance_verified']

@pytest.mark.parametrize('kind',[k for k in p.EVIDENCE_TYPES if k!='SYNTHETIC'])
def test_claim_not_authenticated(kind):
    assert p.eligibility('UK','P1',[ev(kind=kind)],as_of=DAY)['status']=='WITHHELD'

@pytest.mark.parametrize('row',[ev(m='IE'),ev(pid='P2'),ev(ing=0),ev(ing=None),ev(cat='UNKNOWN'),ev(observed_on='2026-12-11'),ev(observed_on='2026-10-01'),ev(source=''),{},None])
def test_invalid_or_inadequate_evidence(row):
    assert p.eligibility('UK','P1',[row],as_of=DAY)['status']=='WITHHELD'

def test_positive_ingestion_overrides_other_claims():
    assert p.eligibility('UK','P1',[ev(),ev(cat='UNKNOWN',ing=True)],as_of=DAY)['status']=='EXCLUDED'

def test_conflicting_non_ingestible_categories_withheld():
    assert p.eligibility('UK','P1',[ev(),ev(cat='OFFICE_ACCESSORY')],as_of=DAY)['status']=='WITHHELD'

def test_food_contact_not_compliance_certification():
    r=p.eligibility('UK','P1',[ev()],as_of=DAY)
    assert 'FOOD_CONTACT_COMPLIANCE_REQUIRED' in r['reasons'] and not r['compliance_verified']

@pytest.mark.parametrize('market',p.MARKETS)
@pytest.mark.parametrize('strategy',p.STRATEGIES)
@pytest.mark.parametrize('method',p.METHODS)
def test_eligible_only_for_offline_analysis(market,strategy,method):
    r=p.gate(market,strategy,method,'P1',[ev(market)],stage='DISCOVERY',as_of=DAY)
    assert r['status']==('OFFLINE_ELIGIBLE' if market in ('UK','IE') else 'MARKET_DISABLED')
    for stage in ('PURCHASE_RECOMMENDATION','REPLENISHMENT'):
        r=p.gate(market,strategy,method,'P1',[ev(market)],stage=stage,as_of=DAY)
        assert not r['offline_analysis_allowed'] and not r['commercial_recommendation_allowed']

@pytest.mark.parametrize('strategy',['GENERIC','PRIVATE_LABEL'])
def test_reference_not_proposed_product(strategy):
    with pytest.raises(ValueError,match='REFERENCE_IS_NOT_PROPOSED_PRODUCT'):
        p.scope('UK',strategy,'FBA','P1',reference_id='P1')
    r=p.gate('UK',strategy,'FBA','P2',[ev(pid='P1')],stage='RANKING',as_of=DAY,reference_id='P1')
    assert r['status']=='WITHHELD'

def test_legacy_reuse_and_market_config():
    from phase40a_orchestration import MARKETS,route
    for market,currency in MARKETS.items():
        assert p.market_config(market)['currency']==currency
        for engine in ('RESELLING','FBA_LAUNCH'):
            assert route(market,engine)['status']=='OFFLINE_ROUTE_READY'
    r=p.scope('UK','PRIVATE_LABEL','FBM','NEW',reference_id='OLD',supplier_country='GB',inventory_country='GB')
    assert r['business']['establishment']=='IE' and r['currency']=='GBP' and r['business']['reporting_currency']=='EUR'
    assert r['business']['available_eur']=='600'
    assert all(v is None for v in p.market_config('US')['configuration'].values())

def test_invalid_scope_and_budget():
    for args in [('XX','GENERIC','FBA'),('UK','FBA_LAUNCH','FBA'),('UK','GENERIC','OTHER')]:
        with pytest.raises(ValueError):p.scope(*args,'P1')
    for budget,reserve in [(499,20),(1001,20),(750,51),(True,20)]:
        with pytest.raises(ValueError):p.business(budget,reserve)

def test_report_legacy_rows_never_upgraded():
    r=p.report()
    assert r['legacy_counts']=={'Rejected':9} and r['legacy_withheld']==9
    assert len(r['legacy_routes'])==4 and all(x['status']=='OFFLINE_ROUTE_READY' for x in r['legacy_routes'])
    assert all(x['status']=='WITHHELD' and not x['purchases_enabled'] for x in r['legacy_rows'])
    assert r['example_counts']=={'OFFLINE_ELIGIBLE':12,'MARKET_DISABLED':6,'EXCLUDED':18,'WITHHELD':18}
    assert r['verified_opportunities']==0 and r['database_writes']==0


def test_configuration_references_cannot_activate_a_market():
    r=p.market_config('US',settings={'provider_coverage':'fixture:coverage','tax_rules':'fixture:tax'})
    assert r['research_scope']=='FUTURE_DISABLED' and not r['configuration_verified'] and not r['live_authorized']
    assert r['configuration']['tax_rules']=='fixture:tax'
    with pytest.raises(ValueError):p.market_config('US',settings={'live_authorized':'true'})
    with pytest.raises(ValueError):p.market_config('UK',settings={'tax_rules':True})


def test_legacy_adapter_rejects_unsafe_rows():
    from phase41_recommendations import report
    row=report()['rows'][0]
    with pytest.raises(ValueError,match='UNSAFE_REPORT'):
        p.legacy_adapter(dict(row,purchases_enabled=True),as_of=DAY)
    a=p.legacy_adapter(row,as_of=DAY)
    if row['identity']['engine']=='FBA_LAUNCH':
        assert a['strategy_candidates']==['GENERIC','PRIVATE_LABEL']
        assert a['product_id']==row['identity']['design_id']


def test_no_environment_override_or_network(monkeypatch):
    import socket
    def forbidden(*args,**kwargs):raise AssertionError('Network forbidden')
    monkeypatch.setattr(socket.socket,'connect',forbidden)
    monkeypatch.setattr(socket,'create_connection',forbidden)
    monkeypatch.setenv('RESEARCH_PROVIDER_NETWORK_ENABLED','true')
    monkeypatch.setenv('PHASE42_EMAIL_ENABLED','true')
    monkeypatch.setenv('KEEPA_API_KEY','fake-not-a-real-key')
    r=p.report()
    assert r['network_requests']==0 and r['paid_calls']==0 and not r['purchases_enabled'] and not r['live_authorized']
