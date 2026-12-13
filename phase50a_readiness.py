"""Read-only repository readiness inventory; never authorizes live operations."""
import argparse
import hashlib
import json
from pathlib import Path
from phase44f_dashboard import build_unified, load_inputs

WORKFLOWS = ('phase43j-regression.yml', 'phase43k-diagnostic.yml')
REQUIRED = ('phase43j_control.py','phase43k_observer.py','phase43k_external.py','phase43i_readiness.py','requirements.txt','.github/workflows/phase43k-recovery-validation.yml','.github/workflows/phase42-permanent-run.yml', *('.github/workflows/phase44'+p+'.yml' for p in ('a-dashboard','b-opportunities','c-strategy','d-reporting','e-launch','f-dashboard')))
GATES = {'scheduler_commissioning':'4.3K','authorized_provider_and_cost_limits':'5.0B','historical_demand_and_competition':'5.0C','tax_currency_and_fee_verification':'5.0D','supplier_and_regulatory_evidence':'5.0E','render_dashboard':'5.0F','transactional_outbox_and_email':'5.0G','controlled_end_to_end_research':'5.0H','production_and_purchase_authorization':'5.1'}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inventory(root, expected):
    rows=[]
    for name in WORKFLOWS:
        active=root/'.github/workflows'/name; misplaced=root/'.github'/name
        a=sha(active) if active.is_file() else None
        b=sha(misplaced) if misplaced.is_file() else None
        target=expected[name]
        state=('ACTIVE_MISSING' if a is None else 'ACTIVE_DIFFERS_FROM_ARCHIVE' if a!=target else 'MISPLACED_DIFFERENT' if b and b!=a else 'MISPLACED_IDENTICAL' if b else 'MATCHES_ARCHIVE')
        rows.append(dict(name=name,active_sha256=a,misplaced_sha256=b,archived_sha256=target,status=state))
    return rows

def audit(root, expected):
    rows=inventory(root,expected)
    missing=[p for p in REQUIRED if not (root/p).is_file()]
    dashboard=build_unified(*load_inputs(root))
    if dashboard['mode']!='SYNTHETIC_OFFLINE_ONLY' or any(dashboard[k] is not False for k in ('live_authorized','production_ready','purchases_enabled','commercial_reporting_enabled')):
        raise ValueError('Unsafe dashboard state')
    if any(dashboard[k]!=0 for k in ('network_requests','database_writes','paid_calls','emails_sent','orders_placed','verified_live_opportunities')):
        raise ValueError('Unexpected dashboard action')
    return {'phase':'5.0A','status':'OFFLINE_READINESS_AUDIT_COMPLETE','activation_status':'BLOCKED','mode':'READ_ONLY_OFFLINE','workflow_inventory':rows,'missing_required_paths':missing,'repository_layout_status':'REVIEW_REQUIRED' if missing or any(r['status']!='MATCHES_ARCHIVE' for r in rows) else 'ARCHIVE_MATCH_ONLY','dashboard_status':dashboard['status'],'dashboard_input_sha256':dashboard['input_sha256'],'prior_gate_labels':dashboard['remaining_gates'],'integration_gates':[{'gate':k,'stage':v,'status':'UNVERIFIED'} for k,v in GATES.items()],'live_authorized':False,'production_ready':False,'purchases_enabled':False,'commercial_reporting_enabled':False,'scope':'Local file presence, byte fingerprints and synthetic recomputation only; no live service or credential validation.'}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=Path('.')); p.add_argument('--output',type=Path,required=True); a=p.parse_args()
    expected=json.loads((a.root/'fixtures/phase50a/workflow-fingerprints.json').read_text()); r=audit(a.root,expected); a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(r,indent=2)+'\n'); print(r['status']); print('LIVE ACTIVATION: '+r['activation_status'])
if __name__=='__main__': main()
