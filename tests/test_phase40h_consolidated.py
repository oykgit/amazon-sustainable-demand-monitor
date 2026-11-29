import copy
import json
from pathlib import Path
import pytest
from phase40h_consolidated import archive_reports, audit, run, NAMES, GATES

@pytest.fixture(scope='module')
def archived():
    return archive_reports()[0]


def test_archived_evidence_and_cumulative_identities():
    r=run(); assert r['status']=='ARCHIVED_ONLY'; assert not r['archived']['failures']; assert r['archived']['assessments']==9; assert len(r['archive_sha256'])==8
    assert r['phase40_complete'] is False and r['outstanding_gates']==GATES


def test_archive_only_cannot_claim_fresh_pass():
    assert 'fresh' not in run()


@pytest.mark.parametrize('case', ['unsafe','unsafe_type','missing_safety','route','count','spread','fx','history','price','fee','margin','stress','capital','queue','usage','dashboard','gates','promotion','mode','archive_parity'])
def test_tampering_is_detected(archived,case):
    r=copy.deepcopy(archived); a=r['E']['assessments'][0]; b=a['financial']['baseline']
    if case=='unsafe':r['G']['rows'][0]['purchases_enabled']=True
    elif case=='unsafe_type':r['E']['paid_calls']=False
    elif case=='missing_safety':del r['E']['production_ready']
    elif case=='route':r['A']['blocked_provider_routes'][0]['provider']='synthetic'
    elif case=='count':r['B']['query_routes']+=1
    elif case=='spread':r['C']['lanes'][0]['assessments'][0]['pre_fee_spread']='11.00'
    elif case=='fx':r['C']['lanes'][1]['assessments'][0]['illustrative_commitment_eur']='100.00'
    elif case=='history':a['history'][0]['market']='UK'
    elif case=='price':a['linked_price']='21.00'
    elif case=='fee':b['fee_cash']='0.00'
    elif case=='margin':b['margin_percent']='100.00'
    elif case=='stress':a['financial']['severe']['unit_contribution']='99.00'
    elif case=='capital':b['funding_gap_eur']='99.00'
    elif case=='queue':r['PG']['queue'][0]['id']='0'*64
    elif case=='usage':r['F']['simulated_usage'][0]['units']=6
    elif case=='dashboard':r['G']['rows'][0]['baseline_contribution']='100.00'
    elif case=='gates':r['G']['outstanding_gates']=[]
    elif case=='promotion':a['status']='CANDIDATE'
    elif case=='mode':r['PG']['mode']='PRODUCTION'
    elif case=='archive_parity':r['F']['queue'][0]['due']='2027-01-01T00:00:00+00:00'
    try: result=audit(r)
    except (KeyError,ValueError,TypeError,StopIteration): return # malformed evidence fails closed
    assert result['status']=='FAIL' and result['failures']


def test_fresh_comparison_requires_every_report(archived,tmp_path):
    for key in NAMES:
        if key!='PG':(tmp_path/(key+'.json')).write_text(json.dumps(archived[key]))
    with pytest.raises(FileNotFoundError):run(fresh_dir=tmp_path)


def test_fresh_comparison_detects_change_even_if_arithmetic_unchanged(archived,tmp_path):
    # Copies stand in for fresh files in this unit test, not in the hosted workflow.
    for key in NAMES:(tmp_path/(key+'.json')).write_text(json.dumps(archived[key]))
    assert run(fresh_dir=tmp_path)['status']=='PASS_OFFLINE_AUDIT'
    r=copy.deepcopy(archived['G']);r['extra_note']='changed';(tmp_path/'G.json').write_text(json.dumps(r))
    assert run(fresh_dir=tmp_path)['status']=='FAIL'


def test_original_archive_digest_is_pinned(tmp_path):
    from shutil import copy2
    from phase40h_consolidated import ROOT
    for p in ROOT.glob('*.zip'):copy2(p,tmp_path/p.name)
    p=tmp_path/(NAMES['A']+'-evidence.zip')
    with p.open('ab') as stream:stream.write(b'changed archive bytes')
    assert run(root=tmp_path)['status']=='FAIL'
