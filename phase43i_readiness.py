"""Read-only validation evidence and conservative reconciliation preview."""
import argparse
import json
import os
from pathlib import Path
import xml.etree.ElementTree as ET

FLAGS = ('RESEARCH_PROVIDER_NETWORK_ENABLED','PHASE42_STORAGE_ENABLED','PHASE42_MIGRATION_ENABLED','PHASE42_EMAIL_ENABLED','PHASE42_RENDER_DELIVERY_ENABLED','PHASE43H_REPORTING_ENABLED')
SECRETS = ('KEEPA_API_KEY','DATABASE_URL','DATABASE_READER_URL','DATABASE_INGESTION_URL','DATABASE_ADMIN_URL','EBAY_CLIENT_ID','EBAY_CLIENT_SECRET','BREVO_API_KEY','AUTHORIZED_FEED_URL','PHASE42_RENDER_TOKEN','PHASE42_RENDER_URL')

def check_environment(env):
    return [k for k in FLAGS if env.get(k, '').lower() != 'false'] + [k for k in SECRETS if env.get(k)]

def reconciliation_preview(status):
    if status == 'CONFIRMED_SUCCESS': return 'NO_ACTION'
    if status == 'EXPLICIT_TRANSIENT_PREFLIGHT_FAILURE': return 'REVIEW_BOUNDED_RETRY_POLICY'
    return 'HOLD_FOR_RECONCILIATION'

def summarize(path):
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == 'testsuite' else root.findall('testsuite')
    if not suites: raise ValueError('Missing test suites')
    counts = {k:sum(int(s.attrib[k]) for s in suites) for k in ('tests','failures','errors','skipped')}
    if any(v < 0 for v in counts.values()) or sum(counts[k] for k in ('failures','errors','skipped')) > counts['tests']: raise ValueError('Invalid counts')
    counts['passed'] = counts['tests']-counts['failures']-counts['errors']-counts['skipped']
    return counts

def skip_evidence(path, env, counts):
    root = ET.parse(path).getroot()
    skipped = [(c.get('classname'), c.get('name')) for c in root.iter('testcase') if c.find('skipped') is not None]
    allowed = [('tests.test_phase43h_operations', 'test_pg_enhanced')]
    if counts['skipped'] == 0 and not skipped:
        return [], []
    if (env.get('PHASE40F_LOCAL_PG') == '0' and counts['skipped'] == 1 and skipped == allowed):
        return skipped, []
    return [], skipped or [('UNKNOWN', 'skip count mismatch')]

def report(path, env, exit_code, minimum):
    blockers = check_environment(env)
    try:
        counts = summarize(path)
        expected_skips, unexpected_skips = skip_evidence(path, env, counts)
    except (OSError, ValueError, KeyError, ET.ParseError):
        counts = None
        expected_skips, unexpected_skips = [], []
    passed = not blockers and exit_code == 0 and counts is not None and counts['passed'] >= minimum and not any(counts[k] for k in ('failures','errors')) and not unexpected_skips
    return {'phase':'4.3I','mode':'HOSTED_OFFLINE_TARGETED_REGRESSION','status':'PASS' if passed else 'BLOCKED','test_counts':counts,'expected_skips':expected_skips,'unexpected_skips':unexpected_skips,'postgres_validation_deferred':bool(expected_skips),'minimum_passed':minimum,'pytest_exit_code':exit_code,'unsafe_environment_keys':blockers,'run_id':env.get('GITHUB_RUN_ID'),'run_attempt':env.get('GITHUB_RUN_ATTEMPT'),'event':env.get('GITHUB_EVENT_NAME'),'commit':env.get('GITHUB_SHA'),'reconciliation_fixture':{s:reconciliation_preview(s) for s in ('CONFIRMED_SUCCESS','EXPLICIT_TRANSIENT_PREFLIGHT_FAILURE','UNKNOWN','IN_FLIGHT')},'historical_reconciliation_performed':False,'live_authorized':False,'production_ready':False,'commercial_reporting_enabled':False,'remaining_gates':['FULL_HOSTED_REGRESSION','SCHEDULED_RUN_OBSERVATION','UNATTENDED_RECOVERY_OBSERVATION','PERSISTENT_DUPLICATE_PREVENTION','LIVE_DASHBOARD_INTEGRATION','HISTORICAL_UNCONFIRMED_RECONCILIATION']}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--check-env',action='store_true'); p.add_argument('--xml',default='phase43i-tests.xml'); p.add_argument('--output',default='phase43i-readiness-report.json'); p.add_argument('--exit-code',type=int,default=1); p.add_argument('--minimum',type=int,default=49); a=p.parse_args()
    if a.check_env:
        bad=check_environment(os.environ); print(json.dumps({'unsafe_environment_keys':bad})); return int(bool(bad))
    result=report(a.xml,os.environ,a.exit_code,a.minimum); Path(a.output).write_text(json.dumps(result,indent=2)+'\n'); print(result['status']); return int(result['status']!='PASS')

if __name__=='__main__': raise SystemExit(main())
