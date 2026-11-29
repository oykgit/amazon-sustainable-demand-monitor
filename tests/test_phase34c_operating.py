import pytest
from decimal import Decimal
from phase34c_operating import assess, inputs, demo, SAFETY

def run(**changes):
    rows,c=inputs(); c['operating']=[dict(q,**changes) for q in c['operating']]; return assess(rows,**c)
def pick(report,method='FBA',supplier='FIX-SUP3'):
    return next(x for x in report['rows'] if x['supplier_ref']==supplier and x['method']==method)
@pytest.fixture(scope='module')
def cases(): return demo()['cases']
@pytest.mark.parametrize('method,expected',[('FBA','6.51'),('FBM','5.21')])
def test_baseline(cases,method,expected):
    r=pick(cases['irish_amazon'],method); assert r['contribution_after_operating']==expected; assert r['total_operating_net']=='3.12'; assert r['decision']=='Synthetic operating candidate'
@pytest.mark.parametrize('field,expected',[('advertising_net','1.50'),('storage_net','0.30'),('refund_net_per_return','20.33'),('fee_credit_per_return','3.00'),('inventory_recovery_per_return','2.07'),('disposal_per_return','0.20'),('incremental_loss_per_return','16.46'),('expected_return_loss','0.82')])
def test_components(cases,field,expected): assert pick(cases['irish_amazon'])[field]==expected
@pytest.mark.parametrize('field',['acos_percent','paid_share_percent','return_percent','refund_share_percent','fee_credit_percent','resellable_percent','salvage_percent','storage_monthly','holding_months','extended_storage','return_handling','disposal_per_unsellable_return','nonreturn_inventory_loss_net','other_net'])
def test_missing(field):
    r=pick(run(**{field:None})); assert r['decision']=='Review'; assert r['contribution_after_operating'] is None; assert 'OPERATING_COST_INCOMPLETE' in r['reasons']
@pytest.mark.parametrize('changes,field,value',[({'ad_basis':'NET_ORDER'},'advertising_net','1.22'),({'paid_share_percent':'0'},'advertising_net','0.00'),({'return_percent':'0'},'expected_return_loss','0.00'),({'resellable_percent':'100'},'inventory_recovery_per_return','3.45'),({'resellable_percent':'0','salvage_percent':'50'},'inventory_recovery_per_return','1.73'),({'refund_share_percent':'0','fee_credit_percent':'100'},'expected_return_loss','0.00'),({'extended_storage':'2'},'storage_net','2.30'),({'nonreturn_inventory_loss_net':'1'},'contribution_after_operating','5.51')])
def test_sensitivity(changes,field,value): assert pick(run(**changes))[field]==value
@pytest.mark.parametrize('changes',[{'currency':'GBP'},{'market':'UK'},{'target_asin':'B000000002'},{'offer_ref':'unknown'},{'cost_basis':'UNKNOWN'},{'ad_basis':'UNKNOWN'},{'return_percent':'101'},{'other_net':'-1'},{'holding_months':'37'},{'observed_at':'2027-01-01T00:00:00Z'}])
def test_invalid(changes):
    with pytest.raises(ValueError): run(**changes)
def test_stale():
    r=pick(run(observed_at='2026-09-01T00:00:00Z')); assert 'STALE_OPERATING_QUOTE' in r['reasons']; assert r['contribution_after_operating'] is None
@pytest.mark.parametrize('conflict',[False,True])
def test_duplicate(conflict):
    rows,c=inputs(); q=c['operating'][0]; c['operating'].append(dict(q,other_net='1') if conflict else dict(q)); r=assess(rows,**c)
    assert r['duplicate_quotes']==int(not conflict); assert r['conflicting_quotes']==int(conflict)
    if conflict: assert 'CONFLICTING_OPERATING_QUOTE' in pick(r,q['method'],q['supplier_ref'])['reasons']
@pytest.mark.parametrize('name',['high_ads','high_returns','extended_storage'])
def test_negative(cases,name): assert pick(cases[name])['decision']=='Rejected'; assert 'NONPOSITIVE_AFTER_OPERATING_COSTS' in pick(cases[name])['reasons']
def test_missing_quote(cases): assert pick(cases['missing_quote'])['decision']=='Review'; assert pick(cases['missing_quote'])['total_operating_net'] is None
def test_prior_reject(cases): assert pick(cases['irish_amazon'],supplier='FIX-SUP4')['decision']=='Rejected'
def test_prior_review(cases): assert pick(cases['uk_fba'])['decision']=='Review'
def test_ebay(cases): assert {r['method'] for r in cases['irish_ebay']['rows']}=={'FBM'}
def test_safety_and_arithmetic(cases):
    for c in cases.values():
        for r in c['rows']:
            assert all(r[k]==v for k,v in SAFETY.items())
            if r['total_operating_net'] is not None:
                assert sum(Decimal(r[k]) for k in ('advertising_net','storage_net','expected_return_loss','other_operating_net','nonreturn_inventory_loss_net'))==Decimal(r['total_operating_net'])
                assert Decimal(r['remaining_contribution'])-Decimal(r['total_operating_net'])==Decimal(r['contribution_after_operating'])
