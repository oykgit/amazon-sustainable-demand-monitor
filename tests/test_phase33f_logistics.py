import pytest
from phase33f_logistics import assess, logistics_fixture, demo
from phase33e_suppliers import fixtures

def run(change=None, index=0, **kwargs):
    rows,c=fixtures(); q=logistics_fixture(c)
    if change: q[index].update(change)
    return assess(rows,logistics=q,**c,**kwargs)

def offer(r,i=1): return next(x for x in r['offers'] if x['offer_ref']==f'FIX-O{i}')

def test_cash_net():
    x=offer(run()); assert x['cash_total']=='105.00' and x['net_landed_total']=='90.00' and x['net_landed_per_pack']=='9.00'
def test_budget(): assert 'BUDGET_EXCEEDED' in offer(run(),4)['hard_flags']
def test_budget_boundary(): assert 'BUDGET_EXCEEDED' not in offer(run(budget_eur='500',reserve_percent=20),3)['hard_flags']
def test_recoverable_cash(): assert offer(run({'vat_cash':'500','vat_recoverable':'500'}))['cash_required_eur']=='590.00'
def test_nonrecoverable(): assert offer(run({'vat_recoverable':'0'}))['net_landed_total']=='105.00'
@pytest.mark.parametrize('field',['freight','duty','preparation','other','vat_cash','vat_recoverable'])
def test_missing_cost(field):
    x=offer(run({field:None})); assert x['cash_total'] is None and x['status']=='REVIEW_REQUIRED'
@pytest.mark.parametrize('field',['business_identity','trading_documents','product_compliance','delivery_evidence'])
def test_failed_check(field): assert offer(run({field:'FAIL'}))['status']=='SYNTHETIC_REJECT'
@pytest.mark.parametrize('field',['business_identity','trading_documents','product_compliance','delivery_evidence'])
def test_unknown_check(field): assert offer(run({field:'UNKNOWN'}))['status']=='REVIEW_REQUIRED'
def test_pack_conflict(): assert offer(run(),5)['status']=='SYNTHETIC_REJECT'
def test_unknown_moq(): assert offer(run(),6)['cash_total'] is None
def test_lead(): assert 'LONG_LEAD_TIME' in offer(run({'lead_days':31}))['reasons']
def test_parcel(): assert 'PARCEL_OUTSIDE_ENVELOPE' in offer(run({'weight_g':13000}))['reasons']
def test_missing_parcel(): assert 'PARCEL_UNKNOWN' in offer(run({'weight_g':None}))['reasons']
def test_fx_stale(): assert offer(run({'fx_observed_at':'2026-11-01T00:00:00Z'}))['cash_required_eur'] is None
def test_quote_stale(): assert offer(run({'observed_at':'2026-11-01T00:00:00Z'}))['cash_total'] is None
@pytest.mark.parametrize('change',[{'vat_recoverable':'16'},{'freight':'-1'},{'market':'UK'},{'moq_packs':11},{'fx_eur_per_currency':'2'},{'lead_days':True}])
def test_invalid(change):
    with pytest.raises(ValueError): run(change)
def test_duplicates():
    rows,c=fixtures(); q=logistics_fixture(c); assert assess(rows,logistics=q+[q[0]],**c)['duplicate_quotes']==1

def test_conflicts():
    rows,c=fixtures(); q=logistics_fixture(c); x=offer(assess(rows,logistics=q+[dict(q[0],freight='99')],**c)); assert x['cash_total'] is None and x['status']=='REVIEW_REQUIRED'
def test_missing_quote():
    rows,c=fixtures(); assert offer(assess(rows,logistics=[],**c))['status']=='REVIEW_REQUIRED'
def test_uk():
    r=demo()['cases']['uk_fba']; assert offer(r)['cash_required_eur']=='126.00' and offer(r)['status']=='REVIEW_REQUIRED'
def test_safety():
    for r in demo()['cases'].values():
        assert not any(r[k] for k in ('network_requests','paid_calls','database_writes','verified_opportunities','live_authorized','purchases_enabled','production_ready'))
