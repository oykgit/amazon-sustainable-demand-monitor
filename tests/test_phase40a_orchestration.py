import copy
import socket
import pytest
from phase40a_orchestration import route, policy, execute, report, merge, safe, SAFETY, MARKETS, ENGINES

@pytest.fixture(scope='module')
def rehearsal():
    return report()

@pytest.mark.parametrize('market,engine',[(m,e) for m in MARKETS for e in ENGINES])
def test_route(market,engine):
    r=route(market,engine)
    assert r['currency']==MARKETS[market] and r['engine']==engine and r['status']=='OFFLINE_ROUTE_READY'
    assert all(p['status']=='SYNTHETIC_CONTRACT_ONLY' for p in r['provider_plans'])
    assert r['available_eur']=='600'

@pytest.mark.parametrize('budget,reserve',[(499,20),(1001,20),(750,-1),(750,51),(True,20),(750,True),(750,20.0)])
def test_invalid_policy(budget,reserve):
    with pytest.raises(ValueError): policy(budget,reserve)

@pytest.mark.parametrize('market,engine',[('US','RESELLING'),('IE','OTHER')])
def test_invalid_route(market,engine):
    with pytest.raises(ValueError): route(market,engine)

@pytest.mark.parametrize('provider',['keepa','authorized_feed','amazon_official','dataforseo'])
def test_blocked_provider(provider,monkeypatch):
    def fail(*a,**k): raise AssertionError('blocked provider entered analysis')
    monkeypatch.setattr('phase40a_orchestration.inputs',fail)
    r=execute('IE','RESELLING',provider=provider)
    assert r['status']=='BLOCKED' and not r['rows']


def test_deterministic_keys():
    assert route('IE','RESELLING')['run_key']==route('IE','RESELLING')['run_key']
    assert len({route(m,e,budget=b)['run_key'] for m in MARKETS for e in ENGINES for b in (500,750,1000)})==12


def test_report_counts(rehearsal):
    assert rehearsal['assessed']==48 and rehearsal['counts']=={'Rejected':40,'Review':8}
    assert len(rehearsal['lanes'])==4 and len(rehearsal['blocked_provider_routes'])==16


def test_full_route_scope(rehearsal):
    for lane in rehearsal['lanes']:
        assert len(lane['rows'])==12
        assert len({(r['supplier_ref'],r['offer_ref'],r['method']) for r in lane['rows']})==12
        for row in lane['rows']:
            assert all(row[k]==lane['scope'][k] for k in ('market','currency','engine'))
            assert row['target_asin']==lane['target_asin']
            assert row['demand_status']=='SYNTHETIC_24_MONTH_CANDIDATE'
            assert 'HISTORICAL_PRICE_NOT_LINKED_TO_FINANCIAL_SCENARIO' in row['reasons']
            if row['engine']=='FBA_LAUNCH': assert 'NEW_PRODUCT_SPECIFICATION_NOT_ASSESSED' in row['reasons']
            if 'Rejected' in (row['finance_decision'],row['competition_decision']): assert row['decision']=='Rejected'


def test_safety(rehearsal):
    safe(rehearsal)
    for lane in rehearsal['lanes']:
        safe(lane); safe(lane['scope'])
        for row in lane['rows']: safe(row)
    for r in rehearsal['blocked_provider_routes']: safe(r)


def test_no_socket_or_dns(monkeypatch):
    def forbidden(*args,**kwargs): raise AssertionError('unexpected network')
    monkeypatch.setattr(socket,'socket',forbidden)
    monkeypatch.setattr(socket,'getaddrinfo',forbidden)
    assert execute('IE','RESELLING')['status']=='SYNTHETIC_REHEARSAL_COMPLETE'


@pytest.fixture
def contract():
    scope=route('IE','RESELLING'); t='B000000001'; base=dict(market='IE',currency='EUR',engine='RESELLING',**SAFETY)
    demand=dict(base,phase='3.2F',mode='OFFLINE_HEURISTIC_ONLY',source='synthetic',asin=t,status='SYNTHETIC_24_MONTH_CANDIDATE',months=24,historical_score=100)
    c=dict(base,target_asin=t,supplier_ref='S',offer_ref='O',decision='Candidate',score=100)
    comp=dict(base,phase='3.3G',mode='SYNTHETIC_OFFLINE_ONLY',rows=[c])
    finance=[dict(c,method=m,marketplace='AMAZON',peak_cash_eur='100',funding_gap_eur='0',available_eur='600') for m in ('FBA','FBM')]
    return scope,t,demand,comp,finance


def test_no_promotion(contract):
    assert all(r['decision']=='Review' for r in merge(*contract))


@pytest.mark.parametrize('change',[{'status':'REJECT_UPSTREAM_OR_PRICE'},{'status':'BLOCKED_INSUFFICIENT_EVIDENCE'},{'status':'PROVISIONAL_12_MONTH_CANDIDATE','months':12}])
def test_history_gate(contract,change):
    contract[2].update(change)
    assert all(r['decision']==('Rejected' if change['status'].startswith('REJECT') else 'Review') for r in merge(*contract))


@pytest.mark.parametrize('change',[{'market':'UK'},{'currency':'GBP'},{'engine':'FBA_LAUNCH'},{'target_asin':'B000000002'},{'marketplace':'EBAY'},{'available_eur':'500'},{'live_authorized':True},{'paid_calls':1},{'decision':'Unknown'},{'funding_gap_eur':'-1'}])
def test_bad_financial_scope(contract,change):
    contract[4][0].update(change)
    with pytest.raises(ValueError): merge(*contract)


def test_duplicate_finance(contract):
    contract[4].append(copy.deepcopy(contract[4][0]))
    with pytest.raises(ValueError,match='DUPLICATE_FINANCE'): merge(*contract)


def test_missing_finance(contract):
    contract[4].pop()
    with pytest.raises(ValueError,match='INCOMPLETE_FINANCE_SCOPE'): merge(*contract)


def test_duplicate_supplier(contract):
    contract[3]['rows'].append(copy.deepcopy(contract[3]['rows'][0]))
    with pytest.raises(ValueError,match='DUPLICATE_SUPPLIER'): merge(*contract)


def test_capital_shortfall(contract):
    contract[4][0]['funding_gap_eur']='10'
    assert {r['method']:r['decision'] for r in merge(*contract)}['FBA']=='Rejected'


def test_missing_safety(contract):
    del contract[2]['purchases_enabled']
    with pytest.raises(ValueError,match='MISSING_STAGE_SAFETY'): merge(*contract)
