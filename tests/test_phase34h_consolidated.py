import copy
import pytest
from phase34h_consolidated import load, audit, index, close

@pytest.fixture(scope='module')
def reports(): return load()[0]

def test_cumulative_evidence(reports):
    assert len(reports)==7

def test_archived_fee_regression_detected(reports):
    result=audit(reports)
    assert result['status']=='FAIL'
    assert any('irish_ebay' in x and 'fee_net' in x for x in result['failures'])

def test_rejection_preserved(reports):
    result=audit(reports)
    assert result['counts']=={'Review':13,'Rejected':65}
    assert not any(x.startswith('rejection_priority') for x in result['failures'])

def test_cash_reconciles(reports):
    result=audit(reports)
    assert result['checks']['capital_daily_cash']==4650
    assert not any(x.startswith('capital_') for x in result['failures'])

def test_duplicate_rejected(reports):
    r=reports['G']['rows'][0]
    with pytest.raises(ValueError): index([r,r])

def test_unsafe_flag_detected(reports):
    r=copy.deepcopy(reports); r['G']['rows'][0]['purchases_enabled']=True
    assert any(x.startswith('offline_flags') for x in audit(r)['failures'])

def test_score_tampering_detected(reports):
    r=copy.deepcopy(reports); row=next(x for x in r['G']['rows'] if x['score'] is not None); row['score']+=1
    assert any(x.startswith('score_arithmetic') for x in audit(r)['failures'])

def test_gate_tampering_detected(reports):
    r=copy.deepcopy(reports); row=next(x for x in r['G']['rows'] if x['decision']=='Rejected'); row['decision']='Candidate'
    assert any(x.startswith('rejection_priority') for x in audit(r)['failures'])

def test_ledger_tampering_detected(reports):
    r=copy.deepcopy(reports); row=next(x for x in r['F']['cases']['irish_amazon']['rows'] if x['simulation']); row['simulation']['ledger'][0]['closing_cash']='0'
    assert any(x.startswith('capital_daily_cash') for x in audit(r)['failures'])

def test_decimal_tolerance():
    assert close('1.00','1.01') and not close('1.00','1.03')
