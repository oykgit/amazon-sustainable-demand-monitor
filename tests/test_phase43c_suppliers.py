import copy
import pytest
from phase43c_suppliers import assess, sample, report, COMMON, SPECIFIC, COSTS
from phase43a_foundation import STRATEGIES

@pytest.mark.parametrize('market',['UK','IE'])
@pytest.mark.parametrize('strategy',STRATEGIES)
def test_strategy(market,strategy):
    a,k,q=sample(market,strategy)
    r=assess(*a,[q,dict(q,supplier_id='FIX-S2',quote_id='FIX-Q2',unit_price='4')],**k)
    assert r['status']=='OFFLINE_PREFERENCE' and r['offline_preference']['supplier_id']=='FIX-S1'
    assert r['offers'][0]['sourcing_cash_eur']=='240.00'
    assert not r['commercial_recommendation_allowed'] and r['purchase_quantity']==r['communications_sent']==0

@pytest.mark.parametrize('field,value',[('market','IE'),('strategy','PRIVATE_LABEL'),('method','FBM'),('product_id','WRONG'),('reference_id','WRONG'),('kind','VERIFIED'),('source',''),('company',''),('country','gb'),('observed_on','2026-12-12'),('observed_on','2026-10-01'),('valid_until','2026-12-10'),('quantity',True),('moq',0),('lead_days',0),('currency','JPY'),('fx_rate','0'),('fx_rate','2'),('fx_date','2026-12-09'),('unit_price','-1'),('unit_price','0'),('unit_price','NaN'),('unit_price',None),('quantity',None),('moq',None),('lead_days',None),('checks',{}),('checks',{'unknown':'PASS'}),('checks',{'business_identity':True})])
def test_invalid_or_missing(field,value):
    a,k,q=sample(); q[field]=value
    r=assess(*a,[q],**k)
    assert r['status']=='DEFER' and r['offline_preference'] is None

@pytest.mark.parametrize('field',COSTS)
@pytest.mark.parametrize('value',[None,'-1'])
def test_costs(field,value):
    a,k,q=sample(); q[field]=value
    assert assess(*a,[q],**k)['status']=='DEFER'

@pytest.mark.parametrize('strategy',STRATEGIES)
@pytest.mark.parametrize('state',['FAIL','UNKNOWN',None])
def test_strategy_checks(strategy,state):
    a,k,q=sample(strategy=strategy)
    for key in COMMON+SPECIFIC[strategy]:
        x=copy.deepcopy(q)
        if state is None: del x['checks'][key]
        else: x['checks'][key]=state
        r=assess(*a,[x],**k)
        assert r['status']==('REJECT' if state=='FAIL' else 'DEFER')

@pytest.mark.parametrize('which',['target','reference'])
@pytest.mark.parametrize('classification',['excluded','missing','real'])
def test_gate(which,classification):
    a,k,q=sample(); key=a[3 if which=='target' else 4]
    if classification=='excluded': a[-1][key][0].update(category='PET_FOOD',intended_ingestion=True)
    elif classification=='missing': a[-1][key]=[]
    else: a[-1][key][0]['kind']='VERIFIED'
    r=assess(*a,[q],**k)
    assert r['status']==('REJECT' if classification=='excluded' else 'DEFER')
    assert not r['offers'] and not r['drafts'] and not r['discovery_plans']

@pytest.mark.parametrize('market',['US','DE','FR','ES','IT'])
def test_disabled(market):
    a,k,q=sample(market); assert not assess(*a,[q],**k)['discovery_plans']

@pytest.mark.parametrize('field,value',[('brand','Another'),('model','Y'),('variant','Red'),('pack_count',2),('gtin','5901234123457')])
def test_exact_identity(field,value):
    a,k,q=sample(strategy='BRANDED_RESELLING'); q['identity']=dict(q['identity'],**{field:value})
    assert assess(*a,[q],**k)['status']=='REJECT'

@pytest.mark.parametrize('strategy',['GENERIC','PRIVATE_LABEL'])
def test_spec(strategy):
    a,k,q=sample(strategy=strategy); q['spec_id']='OTHER'; assert assess(*a,[q],**k)['status']=='REJECT'

@pytest.mark.parametrize('change,status',[({'moq':51},'REJECT'),({'role':'RETAIL'},'REJECT'),({'unit_price':'20'},'DEFER')])
def test_limits(change,status):
    a,k,q=sample(); assert assess(*a,[dict(q,**change)],**k)['status']==status

def test_duplicates_conflicts_and_unresolved():
    a,k,q=sample(); assert assess(*a,[q,q],**k)['duplicate_quotes']==1
    r=assess(*a,[q,dict(q,unit_price='4')],**k); assert r['conflicting_quotes']==1 and r['status']=='DEFER'
    assert assess(*a,[q,dict(q,quote_id='FIX-Q2',unit_price=None)],**k)['status']=='DEFER'
    assert assess(*a,[q,{}],**k)['status']=='DEFER'

def test_tie_quantity_and_currency():
    a,k,q=sample(); assert assess(*a,[q,dict(q,quote_id='FIX-Q2')],**k)['reason']=='TIED_QUOTES'
    assert assess(*a,[q,dict(q,quote_id='FIX-Q2',quantity=60)],**k)['reason']=='QUANTITIES_NOT_COMPARABLE'
    r=assess(*a,[dict(q,currency='GBP',fx_rate='1.2')],**k); assert r['offers'][0]['sourcing_cash_eur']=='288.00'

def test_drafts_and_report():
    a,k,q=sample(); r=assess(*a,[],**k); assert r['drafts'][0]['status']=='DRAFT_NOT_SENT' and 'genuinely unbranded' in r['drafts'][0]['body'] and 'No sample order' in r['drafts'][0]['sample_request']
    r=assess(*a,[dict(q,unit_price=None)],**k); assert 'UNIT_PRICE_MISSING' in r['drafts'][0]['requested_fields']
    assert report()['counts']=={'OFFLINE_PREFERENCE':6,'DEFER':4,'REJECT':1}
