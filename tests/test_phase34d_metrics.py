import pytest
from decimal import Decimal as D
from phase34d_metrics import assess, policy_fixture, inputs, demo, first_price, max_landed, model

@pytest.fixture(scope='module')
def report():return demo()

def row(report,case='irish_amazon',supplier='FIX-SUP3',method='FBA'):
    return next(x for x in report['cases'][case]['rows'] if x['supplier_ref']==supplier and x['method']==method)

@pytest.mark.parametrize('method,unit,margin,earn,ratio,orders,price,ceiling', [('FBA','6.51','32.02','551.00','130.72',16,'15.32','9.13'),('FBM','5.21','25.63','421.00','102.88',20,'17.61','7.79')])
def test_baseline(report,method,unit,margin,earn,ratio,orders,price,ceiling):
    r=row(report,method=method)
    assert (r['contribution_per_order'],r['margin_percent'],r['scenario_earnings_before_income_tax'],r['earnings_to_initial_cash_percent'],r['break_even_orders'],r['break_even_item_price'],r['max_economic_landed_cost'])==(unit,margin,earn,ratio,orders,price,ceiling)

@pytest.mark.parametrize('case,counts',[('irish_amazon',(4,2,6)),('uk_fba',(0,6,6)),('irish_ebay',(2,1,3)),('missing_overhead',(0,6,6)),('high_overhead',(0,2,10)),('strict_margin',(0,2,10)),('low_volume',(0,2,10))])
def test_counts(report,case,counts):
    c=report['cases'][case]['counts']; assert tuple(c.get(x,0) for x in ('Synthetic metrics candidate','Review','Rejected'))==counts

@pytest.mark.parametrize('case,reason',[('high_overhead','NONPOSITIVE_SCENARIO_EARNINGS'),('strict_margin','MINIMUM_MARGIN_NOT_MET'),('low_volume','NONPOSITIVE_SCENARIO_EARNINGS'),('missing_overhead','METRICS_POLICY_INCOMPLETE')])
def test_gate(report,case,reason):assert reason in row(report,case)['reasons'] and row(report,case)['decision']!='Synthetic metrics candidate'

def test_upstream_rejection(report):assert row(report,supplier='FIX-SUP4')['decision']=='Rejected'
def test_missing_supplier(report):assert row(report,supplier='FIX-SUP6')['contribution_per_order'] is None

def test_moq_cap(report):assert row(report,supplier='FIX-SUP1')['scenario_orders']==10

def test_safety(report):
    for r in [report]+list(report['cases'].values())+[r for c in report['cases'].values() for r in c['rows']]:
        assert all(r[k]==0 for k in ('network_requests','paid_calls','database_writes','verified_opportunities'))
        assert not any(r[k] for k in ('live_authorized','purchases_enabled','production_ready','roi_verified','break_even_verified'))

@pytest.mark.parametrize('change',[{'market':'UK'},{'currency':'GBP'},{'orders':True},{'orders':0},{'orders':10001},{'minimum_margin_percent':'101'},{'fixed_overhead':'-1'},{'fba_baseline_floor':'7'}])
def test_invalid_policy(change):
    rows,c=inputs(); p=policy_fixture(c);p.update(change)
    with pytest.raises(ValueError):assess(rows,policy=p,**c)

def test_nonmonotonic_cent_search():assert first_price(lambda p: D(0) if p in (D('.03'),D('.07')) else D(-1),10)==D('.03')
def test_no_price():assert first_price(lambda p:D(-1),10) is None

def test_max_cost():assert max_landed(lambda c:D('.07')-c,10)==D('.07')
def test_no_cost():assert max_landed(lambda c:D(-1),10) is None

@pytest.mark.parametrize('method,fulfilment',[('FBA','3.50'),('FBM','4.80')])
def test_price_and_cost_boundary(report,method,fulfilment):
    r=row(report,method=method); rows,c=inputs(); op=next(x for x in c['operating'] if x['supplier_ref']=='FIX-SUP3' and x['method']==method)
    f=lambda p,l:model(p,l,c['sale'],c['fee'],op,D(fulfilment)); price=D(r['break_even_item_price']); ceiling=D(r['max_economic_landed_cost']); target=D(1)
    assert f(price,D('3.45'))>=target and f(price-D('.01'),D('3.45'))<target
    assert f(D(25),ceiling)>=target and f(D(25),ceiling+D('.01'))<target
