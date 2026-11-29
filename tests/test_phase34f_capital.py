from decimal import Decimal as D
import pytest
from phase34f_capital import simulate, demo, policy_for, validate, SAFETY
from phase34c_operating import inputs

def run(**changes):
    p=dict(quantity=10,lead=2,daily=2,payout=3,horizon=20,available=D('100'),upfront=D('30'),overhead=D('5'),storage=D('5'),dispatch=D('2'),settlement=D('10'))
    return simulate(**dict(p,**changes))

def test_complete():
    r=run(); assert r['completed_cycle'] and r['complete_cycle_days']==10 and r['hypothetical_repeat_cycles']==2

def test_ledger_conservation():
    r=run(); cash=D(60)
    for x in r['ledger']:
        cash+=D(x['settled_cash'])-D(x['dispatch_cash']); assert cash==D(x['closing_cash'])
    assert cash==D('140')

def test_lead(): assert [x['orders'] for x in run()['ledger'][:3]]==[0,0,2]
def test_lag(): assert [x['settled_cash'] for x in run()['ledger'][:6]]==['0.00']*5+['20.00']
def test_zero_lag(): assert run(payout=0)['ledger'][2]['settled_cash']=='20.00'
def test_zero_sales():
    r=run(daily=0); assert r['remaining_inventory']==10 and r['sell_through_percent']=='0.00' and not r['completed_cycle']
def test_cap():
    r=run(order_cap=4); assert r['sold_orders']==4 and r['remaining_inventory']==6 and not r['completed_cycle']
def test_shortfall_later_positive():
    r=run(available=D('42')); assert D(r['peak_funding_gap_eur'])>0 and D(r['closing_cash_eur'])>42 and not r['completed_cycle']
def test_intraday():
    r=run(available=D('41'),payout=0); assert r['peak_funding_gap_eur']=='3.00' and not r['completed_cycle']
def test_unsettled():
    r=run(payout=30); assert r['unsettled_receipts_eur']=='100.00' and not r['completed_cycle']
def test_no_recovery(): assert run(settlement=D('1'))['sustained_cash_recovery_day'] is None
def test_stock_conservation():
    r=run(); assert all(x['stock']+sum(y['orders'] for y in r['ledger'][:i+1])==10 for i,x in enumerate(r['ledger']))
def test_horizon_before_lead(): assert run(horizon=1)['period_inventory_turns'] is None
@pytest.mark.parametrize('changes',[{'quantity':0},{'daily':-1},{'lead':True},{'horizon':366},{'order_cap':11},{'settlement':D('NaN')},{'dispatch':D('-1')},{'available':100}])
def test_invalid_simulation(changes):
    with pytest.raises(ValueError):run(**changes)
@pytest.mark.parametrize('changes',[{'market':'UK'},{'scope':'LIVE'},{'payout_days':181},{'daily_orders':True},{'horizon_days':0},{'minimum_sell_through_percent':101},{'operating_cash_buffer_percent':-1}])
def test_invalid_policy(changes):
    _,c=inputs()
    with pytest.raises(ValueError):validate(dict(policy_for(c),**changes),c)
@pytest.fixture(scope='module')
def report():return demo()
def find(report,case,method='FBA'):
    return next(x for x in report['cases'][case]['rows'] if x['supplier_ref']=='FIX-SUP3' and x['method']==method)
def test_integrated_baseline(report):
    r=find(report,'irish_amazon'); assert r['simulation']['peak_funding_gap_eur']=='299.95' and r['cash_inputs']['upfront_eur']=='421.50'
def test_integrated_fbm(report): assert find(report,'irish_amazon','FBM')['simulation']['peak_funding_gap_eur']=='365.50'
def test_missing_payout(report): assert find(report,'missing_payout')['simulation'] is None
def test_slow_sales(report): assert find(report,'slow_sales')['simulation']['remaining_inventory']==47
def test_long_payout(report): assert find(report,'long_payout')['simulation']['unsettled_receipts_eur']=='487.32'
def test_stress_preserved(report): assert all(x['decision']=='Rejected' for c in report['cases'].values() for x in c['rows'] if x['stress_decision']=='Rejected')
def test_safety(report):
    for x in [report,*report['cases'].values(),*(x for c in report['cases'].values() for x in c['rows'])]:assert all(x[k]==v for k,v in SAFETY.items())
def test_counts(report): assert sum(len(c['rows']) for c in report['cases'].values())==78
