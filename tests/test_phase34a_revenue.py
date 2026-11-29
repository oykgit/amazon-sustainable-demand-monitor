import pytest
from phase34a_revenue import assess, demo, financial_fixture, SAFETY
from phase33e_suppliers import fixtures
from phase33f_logistics import logistics_fixture

@pytest.fixture
def inputs():
    r,c=fixtures(); s,f=financial_fixture(c); return r,c,s,f,logistics_fixture(c)

def run(i, sale=None, fee='default', **kw):
    r,c,s,f,q=i; return assess(r,sale=s if sale is None else dict(s,**sale),fee=f if fee=='default' else None if fee is None else dict(f,**fee),logistics=q,**c,**kw)

def row(report,n=3): return next(x for x in report['rows'] if x['supplier_ref']==f'FIX-SUP{n}')

def test_baseline(inputs):
    x=row(run(inputs)); assert (x['gross_revenue'],x['output_vat'],x['net_revenue'],x['referral_fee'],x['fee_cash'],x['fee_net'],x['partial_contribution'])==('25.00','4.67','20.33','3.75','4.61','3.75','13.13')
@pytest.mark.parametrize('change,expected',[({'gross_shipping':'5'},'30.00'),({'gross_item':'10'},'10.00'),({'output_vat_percent':'0'},'25.00')])
def test_revenue(inputs,change,expected):
    x=row(run(inputs,sale=change)); assert x['net_revenue' if 'output_vat_percent' in change else 'gross_revenue']==expected
@pytest.mark.parametrize('change,field,expected',[({'minimum':'5'},'referral_fee','5.00'),({'fixed':'0.30'},'fee_net','4.05'),({'basis':'NET_ORDER'},'referral_fee','3.05'),({'fee_vat_recovery_percent':'0'},'fee_net','4.61'),({'fee_vat_recovery_percent':'50'},'fee_net','4.18'),({'percent':'0','minimum':'0'},'fee_net','0.00')])
def test_fees(inputs,change,field,expected): assert row(run(inputs,fee=change))[field]==expected
@pytest.mark.parametrize('change,reason',[({'gross_shipping':None},'SALE_PRICE_INCOMPLETE'),({'vat_status':'UNKNOWN','output_vat_percent':None},'OUTPUT_VAT_UNKNOWN'),({'output_vat_percent':None},'OUTPUT_VAT_UNKNOWN'),({'observed_at':'2026-10-01T00:00:00Z'},'STALE_SALE')])
def test_missing_sale(inputs,change,reason):
    x=row(run(inputs,sale=change)); assert x['decision']=='Review' and x['partial_contribution'] is None and reason in x['reasons']
@pytest.mark.parametrize('change,reason',[(None,'FEE_SCHEDULE_MISSING'),({'minimum':None},'FEE_COMPONENT_INCOMPLETE'),({'fee_vat_percent':None},'FEE_COMPONENT_INCOMPLETE'),({'effective_until':'2026-11-02T00:00:00Z'},'FEE_SCHEDULE_STALE_OR_INACTIVE'),({'observed_at':'2026-10-01T00:00:00Z'},'FEE_SCHEDULE_STALE_OR_INACTIVE')])
def test_missing_fee(inputs,change,reason):
    x=row(run(inputs,fee=change)); assert x['decision']=='Review' and x['partial_contribution'] is None and reason in x['reasons']
@pytest.mark.parametrize('change',[{'currency':'GBP'},{'market':'UK'},{'target_asin':'B000000000'},{'engine':'FBA_LAUNCH'},{'gross_item':'0'},{'output_vat_percent':'101'},{'observed_at':'2027-01-01T00:00:00Z'},{'vat_status':'NOT_REGISTERED'}])
def test_bad_sale(inputs,change):
    with pytest.raises(ValueError): run(inputs,sale=change)
@pytest.mark.parametrize('change',[{'market':'UK'},{'currency':'GBP'},{'category':'OTHER'},{'marketplace':'EBAY'},{'percent':'101'},{'basis':'OTHER'},{'minimum':'-1'},{'effective_from':'2027-01-01T00:00:00Z'}])
def test_bad_fee(inputs,change):
    with pytest.raises(ValueError): run(inputs,fee=change)
def test_nonregistered(inputs):
    x=row(run(inputs,sale={'vat_status':'NOT_REGISTERED','output_vat_percent':None},fee={'fee_vat_recovery_percent':'0'})); assert x['net_revenue']=='25.00' and x['partial_contribution'] is None and x['decision']=='Review'
def test_nonregistered_recovery_invalid(inputs):
    with pytest.raises(ValueError): run(inputs,sale={'vat_status':'NOT_REGISTERED','output_vat_percent':None})
def test_upstream_rejections(inputs):
    r=run(inputs); assert all(row(r,n)['decision']=='Rejected' for n in (4,5)); assert row(r,6)['decision']=='Review'
def test_low_price(inputs): assert row(run(inputs,sale={'gross_item':'2'}))['decision']=='Rejected'
def test_budget(inputs): assert row(run(inputs,budget_eur='500',reserve_percent=50))['decision']=='Rejected'
def test_demo():
    d=demo(); assert len(d['cases'])==7; assert all(r[k]==v for c in d['cases'].values() for r in c['rows'] for k,v in SAFETY.items()); assert not any(r['decision']=='Synthetic partial candidate' for r in d['cases']['uk_fba']['rows'])
def test_ebay():
    x=row(demo()['cases']['irish_ebay']); assert x['fee_net']=='4.05' and x['marketplace']=='EBAY'

def test_shared_ebay_fee_fixture(inputs):
    r,c,_,_,q=inputs
    s,f=financial_fixture(c,'EBAY')
    assert f['fixed']=='0.30'
    assert financial_fixture(c,'AMAZON')[1]['fixed']=='0'
    result=assess(r,sale=s,fee=f,logistics=q,**c)
    assert result==demo()['cases']['irish_ebay']
    assert row(result)['fee_cash']=='4.98'
    assert row(result)['fee_net']=='4.05'
    assert row(result)['partial_contribution']=='12.83'
