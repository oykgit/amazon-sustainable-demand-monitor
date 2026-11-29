import copy
import pytest
import phase33h_verify as h

@pytest.fixture(scope='module')
def evidence():
    return [m.demo() for m in (h.a,h.b,h.c,h.d,h.e,h.f)],h.g.research()

def test_consolidated():
    r=h.verify(); assert r['status']=='PASS' and r['checks_passed']==r['checks_total']==37
    assert r['filter_combinations']==180 and r['underlying_scenarios']==39

@pytest.mark.parametrize('field,value,check',[
    ('score',99,'score_arithmetic'),('component_coverage_points',99,'coverage_arithmetic'),
    ('cash_required_eur','999.00','source_financials'),('decision','Rejected','source_decisions'),
    ('currency','GBP','market_currency'),('network_requests',1,'offline_flags'),
    ('purchases_enabled',True,'offline_flags'),('supplier_ref','UNKNOWN','source_scope'),
    ('reasons',['UNRESOLVED'],'candidate_gate'),('components',{'seller':100},'score_components'),
])
def test_tampered_row(evidence,field,value,check):
    reports,dashboard=copy.deepcopy(evidence); dashboard['rows'][0][field]=value
    assert h.evaluate(reports,dashboard)[check] is False

def test_duplicate_row(evidence):
    reports,dashboard=copy.deepcopy(evidence); dashboard['rows'].append(dashboard['rows'][0]); assert not h.evaluate(reports,dashboard)['source_scope']

def test_tampered_totals(evidence):
    reports,dashboard=copy.deepcopy(evidence); dashboard['counts']['Candidate']=8; assert not h.evaluate(reports,dashboard)['decision_totals']

def test_tampered_vat(evidence):
    reports,dashboard=copy.deepcopy(evidence); reports[-1]['cases']['irish']['offers'][0]['net_landed_total']='0'; assert not h.evaluate(reports,dashboard)['vat_cash_separation']

def test_tampered_brand(evidence):
    reports,dashboard=copy.deepcopy(evidence); reports[2]['cases']['overlap']['major_or_amazon_count']=8; assert not h.evaluate(reports,dashboard)['brand_overlap']
