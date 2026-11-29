import pytest
from phase34b_fulfilment import assess, demo, fulfilment_fixture, SAFETY
from phase34a_revenue import financial_fixture
from phase33e_suppliers import fixtures
from phase33f_logistics import logistics_fixture

@pytest.fixture
def inp():
    r,c=fixtures(); q=logistics_fixture(c); s,f=financial_fixture(c); t,e=fulfilment_fixture(c,s,q)
    return dict(rows=r,**c,logistics=q,sale=s,fee=f,schedules=t,extras=e)
def get(report,n=3,m='FBA'):
    return next(x for x in report['rows'] if x['supplier_ref']==f'FIX-SUP{n}' and x['method']==m)
def mutate(inp,field,change,index=0):
    inp[field][index]=dict(inp[field][index],**change); return inp

def test_baseline(inp):
    d=assess(**inp); a=get(d); b=get(d,m='FBM')
    assert (a['fulfilment_net_per_pack'],a['remaining_contribution'],a['combined_upfront_eur'])==('3.50','9.63','421.50')
    assert (b['fulfilment_net_per_pack'],b['remaining_contribution'],b['combined_upfront_eur'])==('4.80','8.33','409.20')
    assert next(x for x in d['comparisons'] if x['supplier_ref']=='FIX-SUP3')['preferred_methods']==['FBA']
@pytest.mark.parametrize('weight,tier',[(500,'FIXTURE_SMALL'),(501,'FIXTURE_LARGE'),(12000,'FIXTURE_LARGE'),(12001,None),(None,None)])
def test_weight(inp,weight,tier):
    mutate(inp,'logistics',{'weight_g':weight}); assert get(assess(**inp),1)['tier']==tier
@pytest.mark.parametrize('dims,tier',[([200,150,100],'FIXTURE_SMALL'),([100,200,150],'FIXTURE_SMALL'),([201,150,100],'FIXTURE_LARGE'),([451,150,100],None)])
def test_dims(inp,dims,tier):
    mutate(inp,'logistics',dict(zip(('length_mm','width_mm','height_mm'),dims))); assert get(assess(**inp),1)['tier']==tier
@pytest.mark.parametrize('recovery,net', [('100','3.50'),('50','3.90'),('0','4.31')])
def test_vat(inp,recovery,net):
    mutate(inp,'extras',{'vat_recovery_percent':recovery}); assert get(assess(**inp),1)['fulfilment_net_per_pack']==net
@pytest.mark.parametrize('field', ['inbound_batch_net','incremental_prep_net','packaging_net','handling_net','surcharge_net','vat_percent','vat_recovery_percent'])
def test_unknown_cost(inp,field):
    mutate(inp,'extras',{field:None}); a=get(assess(**inp),1); assert a['remaining_contribution'] is None and a['decision']=='Review'
@pytest.mark.parametrize('change',[{'currency':'GBP'},{'market':'UK'},{'target_asin':'B000000000'},{'cost_basis':'UNKNOWN'},{'vat_percent':'101'},{'observed_at':'2027-01-01T00:00:00Z'},{'supplier_ref':'UNKNOWN'},{'packaging_net':'-1'}])
def test_bad_extra(inp,change):
    mutate(inp,'extras',change)
    with pytest.raises(ValueError): assess(**inp)
@pytest.mark.parametrize('change',[{'currency':'GBP'},{'marketplace':'EBAY'},{'effective_from':'2027-01-01T00:00:00Z'},{'tiers':[]}])
def test_bad_schedule(inp,change):
    mutate(inp,'schedules',change)
    with pytest.raises(ValueError): assess(**inp)
def test_missing_schedule(inp):
    inp['schedules']=inp['schedules'][1:]; a=get(assess(**inp)); assert a['remaining_contribution'] is None and a['decision']=='Review'
def test_stale_schedule(inp):
    mutate(inp,'schedules',{'observed_at':'2026-10-01T00:00:00Z'}); assert 'FULFILMENT_SCHEDULE_STALE_OR_INACTIVE' in get(assess(**inp))['reasons']
def test_stale_quote(inp):
    mutate(inp,'extras',{'observed_at':'2026-10-01T00:00:00Z'}); assert get(assess(**inp),1)['decision']=='Review'
def test_duplicate(inp):
    inp['extras'].append(dict(inp['extras'][0])); d=assess(**inp); assert d['duplicate_quotes']==1 and len(d['rows'])==12

def test_conflict(inp):
    inp['extras'].append(dict(inp['extras'][0],packaging_net='1')); d=assess(**inp); assert d['conflicting_quotes']==1 and get(d,1)['decision']=='Review'
def test_overlap(inp):
    e=next(x for x in inp['extras'] if x['method']=='FBM'); e['inbound_batch_net']='10'
    with pytest.raises(ValueError): assess(**inp)
def test_budget(inp):
    inp['budget_eur']='500'; a=get(assess(**inp)); assert a['upstream_decision']=='Synthetic partial candidate' and a['decision']=='Rejected' and 'FULFILMENT_UPFRONT_BUDGET_EXCEEDED' in a['reasons']
def test_prior_reject(inp):
    d=assess(**inp); assert all(get(d,n,m)['decision']=='Rejected' for n in (4,5) for m in ('FBA','FBM'))
def test_negative(inp):
    inp['sale']['gross_item']='8'; assert get(assess(**inp))['decision']=='Rejected'
def test_ordered_tiers(inp):
    inp['schedules'][0]['tiers'].reverse()
    with pytest.raises(ValueError): assess(**inp)
def test_missing_quote(inp):
    inp['extras']=inp['extras'][1:]; assert get(assess(**inp),1)['remaining_contribution'] is None

def test_demo():
    d=demo(); assert len(d['cases'])==8
    assert all(r[k]==v for c in d['cases'].values() for r in c['rows'] for k,v in SAFETY.items())
    assert all(r['method']=='FBM' for r in d['cases']['irish_ebay']['rows'])
    assert not any(r['decision']=='Synthetic fulfilment candidate' for r in d['cases']['uk_fba']['rows'])

def test_shared_ebay_fee_propagates():
    from phase34a_revenue import demo as revenue_demo
    a={r['supplier_ref']:r for r in revenue_demo()['cases']['irish_ebay']['rows']}
    b=demo()['cases']['irish_ebay']['rows']
    assert len(b)==len(a)==6
    for r in b:
        assert r['fee_net']==a[r['supplier_ref']]['fee_net']=='4.05'
        assert r['partial_contribution']==a[r['supplier_ref']]['partial_contribution']
