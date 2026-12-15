"""Read-only production gap inventory. No runtime imports or service calls."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

GATES = (
 ('5.1A','APP_WIDE_AUTHENTICATION','Verify authenticated access to every workspace and export; inspect external access policy and unauthorized sessions.'),
 ('5.1A','PROVIDER_BUDGET_AND_AUTHORIZATION','Confirm lawful provider terms, approved endpoints, durable request and monetary limits.'),
 ('5.1B','LIVE_DISCOVERY','Connect authorized source; provenance, classification, non-ingestible eligibility and deduplication.'),
 ('5.1C','LIVE_HISTORY','Twelve complete months; distinguish observed units, estimates and rank proxies; fresh competition evidence.'),
 ('5.1D','NEON_PRODUCTION','Verify schema, least privilege roles, transactional persistence, backup and recovery.'),
 ('5.1E','COMMERCIAL_COSTS','Verify current fees, VAT, customs, FX, landed costs, overhead and realistic share of demand.'),
 ('5.1E','SUPPLIER_AND_COMPLIANCE','Verify supplier identity, quotes, samples, intellectual property and product-specific compliance.'),
 ('5.1E','CAPITAL_AND_REALIZED_PROFIT','Record actual sales, inventory losses, overhead, cash reserve and cumulative net profit; unknown is not zero.'),
 ('5.1F','BREVO_AND_DASHBOARD','Verify actual delivery, deduplication and authorized live dashboard read model.'),
 ('4.3K','SCHEDULER','Verify signed J and K runs, independent evidence and persistent reconciliation.'),
 ('5.1G','LIVE_PIPELINE','Bounded automated research with durable caps, monitoring and recovery; no orders.'),
 ('5.1H','FINAL_ACCEPTANCE','Independent acceptance and explicit approval before commercial launch; purchases remain human-approved.'),
)

def audit(root, reference):
    root=Path(root).resolve()
    if not isinstance(reference,dict) or not reference:
        raise ValueError('Missing reference manifest')
    rows=[]
    for name,expected in sorted(reference.items()):
        p=Path(name)
        if p.is_absolute() or '..' in p.parts or not isinstance(expected,str) or len(expected)!=64 or any(c not in '0123456789abcdef' for c in expected):
            raise ValueError('Invalid reference entry')
        f=root/p
        if not f.resolve().is_relative_to(root) or f.is_symlink():
            status='UNSAFE_PATH'; actual=None
        elif not f.is_file():
            status='MISSING'; actual=None
        else:
            actual=hashlib.sha256(f.read_bytes()).hexdigest()
            status='MATCH' if actual==expected else 'DIFFERENT'
        rows.append(dict(path=name,status=status,expected_sha256=expected,actual_sha256=actual))
    counts={s:sum(r['status']==s for r in rows) for s in ('MATCH','MISSING','DIFFERENT','UNSAFE_PATH')}
    return dict(phase='5.1A',status='READINESS_INVENTORY_COMPLETE',timestamp=dt.datetime.now(dt.timezone.utc).isoformat(),scope='Archived source fingerprint inventory only; no live service verification',counts=counts,files=rows,source_status='ARCHIVE_MATCH_ONLY' if counts['MATCH']==len(rows) else 'REVIEW_REQUIRED',gates=[dict(stage=s,gate=g,requirement=r,status='UNVERIFIED') for s,g,r in GATES],production_ready=False,live_authorized=False,purchases_enabled=False,commercial_reporting_enabled=False,network_requests=0,production_database_writes=0,emails_sent=0,orders_placed=0,actual_sales=None,actual_profit_eur=None,verified_live_opportunities=None)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    reference=json.loads((a.root/'fixtures/phase51a/reference.json').read_text())
    r=audit(a.root,reference)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(r,indent=2)+'\n')
    print(r['status']); print(r['counts']); print('PRODUCTION AUTHORIZATION: BLOCKED')
    return 0 if r['source_status']=='ARCHIVE_MATCH_ONLY' else 1
if __name__=='__main__': raise SystemExit(main())
