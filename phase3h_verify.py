"""Consolidated offline rehearsal; never authorizes production operation."""
import json
from phase3a_readiness import run
from phase3b_oauth_probe import probe
from phase3c_browse import demo as browse_demo
from phase3d_matching import demo as match_demo
from phase3e_storage import demonstration as storage_demo
from phase3f_dashboard import build_preview
from phase3g_collection import run_rehearsal


def verify():
    checks = {}
    def check(name, condition):
        checks[name] = bool(condition)
    a,b,c,d,e,f,g = run(),probe(),browse_demo(),match_demo(),storage_demo(),build_preview(),run_rehearsal(simulate_retry=True)
    check('readiness_default_closed', a['inventory_status']==a['oauth_status']=='NOT_RUN' and a['production_ready'] is False)
    check('oauth_default_closed', b['oauth_status']=='NOT_RUN' and b['token_exposed'] is False)
    check('browse_fixture', c['valid_price_count']==1 and c['shipping_quote_present_count']==1)
    check('matching_fixture', d['match_status']=='STRUCTURED_MATCH_CANDIDATE' and d['illustrative_subtotal_eur']=='17.40' and d['identity_verified'] is False)
    check('storage_fixture', e['inserted']==e['history_count']==1 and e['duplicate_inserted']==0)
    check('dashboard_fixture', f['counts']==dict(STRUCTURED_MATCH_CANDIDATE=1,REVIEW_REQUIRED=1,REJECT_CONFLICT=1) and f['verified_opportunities']==0)
    check('collection_fixture', g['status']=='COMPLETE' and g['markets_completed']==2 and g['counts']==dict(STRUCTURED_MATCH_CANDIDATE=2,REVIEW_REQUIRED=2,REJECT_CONFLICT=2) and g['fixture_observations']==g['history_count']==g['duplicate_insertions_prevented']==6 and g['simulated_attempts']==4 and g['simulated_retries']==2)
    check('budget_fail_closed', run_rehearsal(attempt_budget=1)['status']=='INCOMPLETE')
    for i,r in enumerate((a,b,c,d,e,f,g)):
        check(f'phase_{i}_activation_closed', all(r[k] is False for k in ('browse_collection_authorized','post_activation_authorized')) and all(r[k]==0 for k in ('browse_requests','database_writes','production_database_writes') if k in r) and r.get('purchase_recommendation',False) is False)
    return dict(phase='3.0H',mode='OFFLINE_CONSOLIDATED',status='PASS' if all(checks.values()) else 'FAIL',checks=checks,production_ready=False,browse_collection_authorized=False,post_activation_authorized=False,production_database_writes=0,browse_requests=0,verified_opportunities=0,unverified=['live Browse access and transport','production storage and restoration approval','live deletion processing','unattended scheduled execution','real commercial profitability'])

if __name__=='__main__':
    result=verify(); print(json.dumps(result,indent=2)); raise SystemExit(result['status']!='PASS')
