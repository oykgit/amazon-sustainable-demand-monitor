import pytest
from copy import deepcopy
from decimal import Decimal as D
from phase34e_stress import assess, demo, inputs, policy_fixture, stressed_context, validate, ZERO, MODERATE, SEVERE, FIELDS, SAFETY

@pytest.fixture(scope='module')
def report():return demo()

def row(report, scenario, method='FBA', market='irish_amazon'):
    return next(r for r in report['cases'][market]['scenarios'][scenario]['rows'] if r['supplier_ref']=='FIX-SUP3' and r['method']==method)

@pytest.mark.parametrize('key',FIELDS)
def test_invalid_shock(key):
    with pytest.raises(ValueError):validate(dict(ZERO,**{key:-1}))
@pytest.mark.parametrize('bad',[None,{},dict(ZERO,extra=1),dict(ZERO,price_drop=100),dict(ZERO,extra_months=37),dict(ZERO,volume_drop=True),dict(ZERO,fx_rise=1.5)])
def test_invalid_policy(bad):
    with pytest.raises(ValueError):validate(bad)

def test_no_mutation():
    _,c=inputs(); before=deepcopy(c); stressed_context(c,MODERATE); assert c==before

def test_moderate(report):
    r=row(report,'moderate'); assert (r['stressed_contribution'],r['stressed_earnings'],r['stressed_upfront_eur'])==('3.60','188.00','463.65'); assert r['decision']=='Synthetic stress candidate'

def test_moderate_fbm(report):
    r=row(report,'moderate','FBM'); assert r['stressed_contribution']=='2.17'; assert r['decision']=='Review'

def test_severe(report):
    r=row(report,'severe'); assert r['stressed_earnings']=='-63.40'; assert r['decision']=='Rejected'

def test_severe_fbm(report):assert row(report,'severe','FBM')['stressed_contribution']=='-0.95'

def test_fx_eur(report):assert row(report,'fx_rise')['stressed_upfront_eur']=='421.50'

def test_fx_gbp(report):
    r=row(report,'fx_rise',market='uk_fba'); assert r['stressed_upfront_eur']=='529.20'; assert r['stressed_contribution']==r['baseline_contribution']

def test_budget(report):assert 'STRESSED_BUDGET_EXCEEDED' in row(report,'severe',market='uk_fba')['reasons']

def test_volume(report):
    r=row(report,'volume_drop'); assert r['stressed_orders']==80; assert r['stressed_contribution']==r['baseline_contribution']; assert r['stressed_earnings']=='420.80'

@pytest.mark.parametrize('key',['price_drop','acquisition_rise','advertising_rise','fulfilment_rise','return_points','extra_months'])
def test_single_shock(report,key):
    r=row(report,key); assert D(r['stressed_contribution'])<D(r['baseline_contribution'])

def test_all_reports(report):
    for c in report['cases'].values():
        assert len(c['scenarios'])==10
        for s in c['scenarios'].values():
            assert sum(s['counts'].values())==len(s['rows'])
            for r in s['rows']:
                assert all(r[k]==v for k,v in SAFETY.items())
                if r['baseline_decision']=='Rejected':assert r['decision']=='Rejected'
                if r['baseline_decision']=='Review':assert r['decision']!='Synthetic stress candidate'
                if r['stressed_earnings'] is not None:assert D(r['stressed_earnings'])==D(r['stressed_contribution'])*r['stressed_orders']-D(r['allocated_overhead'])
        assert all(r['decision']!='Synthetic stress candidate' for r in c['summary'])

def test_zero_replay():
    r,c=inputs(); s=assess(r,policy=policy_fixture(c),shocks={'zero':ZERO},**c)['scenarios']['zero']
    for x in s['rows']:assert x['baseline_contribution']==x['stressed_contribution'] and x['baseline_earnings']==x['stressed_earnings']

def test_zero_volume():
    r,c=inputs(); s=assess(r,policy=policy_fixture(c),shocks={'zero':dict(ZERO,volume_drop=100)},**c)['scenarios']['zero']
    assert all(x['stressed_orders'] in (None,0) for x in s['rows']); assert not any(x['decision']=='Synthetic stress candidate' for x in s['rows'])

def test_missing_cost():
    r,c=inputs(); c['operating']=[]; s=assess(r,policy=policy_fixture(c),shocks={'moderate':MODERATE},**c)['scenarios']['moderate']; assert not any(x['decision']=='Synthetic stress candidate' for x in s['rows'])

def test_out_of_model():
    _,c=inputs(); c['operating'][0]['acos_percent']='100'
    with pytest.raises(ValueError,match='STRESS_ACOS'):stressed_context(c,MODERATE)
