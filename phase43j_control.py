"""Offline regression control. No commercial actions or production credentials."""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from phase43i_readiness import check_environment
from phase43k_external import (J_WORKFLOW, EXECUTION_INPUT, external_requested,
                                 claim_external, execution_day)


def claim_decision(current, runs):
    if current['event'] == 'workflow_dispatch':
        return 'MANUAL_REGRESSION'
    if current['event'] != 'schedule' or current['run_attempt'] != 1:
        return 'HOLD'
    day = current['created_at'][:10]
    if not any(r['id'] == current['id'] for r in runs):
        return 'HOLD'
    for r in runs:
        if r['id'] != current['id'] and r['event'] == 'schedule' and r['created_at'][:10] == day and r['run_number'] < current['run_number']:
            return 'HOLD'
    return 'SCHEDULED_REGRESSION'


def api(path):
    repo = os.environ['GITHUB_REPOSITORY']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Invalid repository')
    request = urllib.request.Request('https://api.github.com/repos/'+repo+'/actions/'+path, headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'], 'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def claim():
    current = api('runs/'+str(int(os.environ['GITHUB_RUN_ID'])))
    if current['event'] == 'workflow_dispatch':
        return claim_decision(current, [])
    day = current['created_at'][:10]
    dt.date.fromisoformat(day)
    query = urllib.parse.urlencode({'event':'schedule','created':day,'per_page':100})
    result = api('workflows/'+str(int(current['workflow_id']))+'/runs?'+query)
    if result['total_count'] > len(result['workflow_runs']):
        return 'HOLD'
    return claim_decision(current, result['workflow_runs'])


def pg_config(path):
    import yaml
    doc = yaml.safe_load(Path(path).read_text())
    services = [s for job in doc['jobs'].values() for s in job.get('services', {}).values() if str(s.get('image','')).startswith('postgres:')]
    if len(services) != 1:
        raise ValueError('Expected exactly one PostgreSQL service in Phase 4.3H')
    s = services[0]
    image = s['image']
    if not re.fullmatch(r'postgres:[A-Za-z0-9_.-]+', image):
        raise ValueError('Invalid image')
    env = s['env']
    keys = ('POSTGRES_USER','POSTGRES_PASSWORD','POSTGRES_DB')
    if not all(isinstance(env.get(k),str) and re.fullmatch(r'[A-Za-z0-9_.-]+',env[k]) for k in keys):
        raise ValueError('Nonliteral PostgreSQL configuration')
    ports = [str(p) for p in s.get('ports',[])]
    if len(ports)!=1 or not re.fullmatch(r'[0-9]+:5432',ports[0]):
        raise ValueError('Expected explicit local PostgreSQL port')
    return image, {k:env[k] for k in keys}, ports[0]


def start_pg(path):
    image, env, port = pg_config(path)
    args = ['docker','run','--rm','-d','--name','phase43j-pg','-p','127.0.0.1:'+port]
    for k,v in env.items():
        args += ['-e',k+'='+v]
    subprocess.run(args+[image],check=True,stdout=subprocess.DEVNULL)
    for _ in range(60):
        if subprocess.run(['docker','exec','phase43j-pg','pg_isready','-U',env['POSTGRES_USER'],'-d',env['POSTGRES_DB']],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode == 0:
            return
        time.sleep(2)
    raise RuntimeError('Temporary PostgreSQL did not become ready')


LEGACY_SKIPS = {('tests.test_ebay_phase2r_concurrency', 'test_concurrent_success_only_erases_once'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_concurrency', 'test_failed_worker_allows_waiting_worker_to_retry'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_concurrency', 'test_completed_notification_cannot_repeat_erasure'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_concurrency', 'test_rollback_preserves_original_status'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_concurrency', 'test_notification_fingerprint_remains_stable'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_valid_signed_notification_erases_records'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_invalid_signature_prevents_database_writes'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_tampered_body_prevents_database_writes'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_missing_identity_prevents_database_writes'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_wrong_topic_prevents_database_writes'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_duplicate_authenticated_notification'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_authenticated_erasure_failure_rolls_back'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_authenticated_retry_after_failure'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_unapproved_inventory_blocks_processing'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_e2e', 'test_valid_notification_with_no_matching_records'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_erasure', 'test_actual_synthetic_records_deleted'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_erasure', 'test_unrelated_records_remain_untouched'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_erasure', 'test_failure_after_delete_rolls_back_everything'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_erasure', 'test_invalid_result_rolls_back_real_delete'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_erasure', 'test_duplicate_does_not_delete_new_records'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_erasure', 'test_zero_matching_records'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_multistore', 'test_successful_multistore_erasure'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_multistore', 'test_partial_multistore_failure_rolls_back'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_multistore', 'test_retry_after_partial_failure'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_multistore', 'test_connection_loss_rolls_back_deletion'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_multistore', 'test_recovery_after_connection_loss'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_multistore', 'test_duplicate_multistore_notification'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase2r_postgres', 'test_real_postgres_insert_and_duplicate'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_postgres', 'test_real_postgres_successful_transaction'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_postgres', 'test_real_postgres_rollback'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_postgres', 'test_real_postgres_duplicate_processing'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_postgres', 'test_real_postgres_missing_notification'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase2r_postgres', 'test_real_postgres_fingerprint_storage'): 'Disposable PostgreSQL test not enabled', ('tests.test_ebay_phase3a_http_postgres', 'test_http_commit_and_duplicate'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase3a_http_postgres', 'test_http_rollback_and_retry'): 'Disposable PostgreSQL tests disabled', ('tests.test_ebay_phase3a_http_postgres', 'test_http_tampering_no_write'): 'Disposable PostgreSQL tests disabled', ('tests.test_phase2t3a_postgres.PostgresTests', 'test_readonly_and_permissions'): 'Disposable CI database only', ('tests.test_phase2u', 'test_secure_database_collection_to_delivery'): 'Disposable CI PostgreSQL required', ('tests.test_phase3e_postgres', 'test_postgres_history_duplicate_rollback'): 'Disposable CI PostgreSQL only'}

def evaluate(path, env, rc, minimum, summary=None, *, external=False):
    blockers = check_environment(env)
    if env.get('PHASE40F_LOCAL_PG') != '1': blockers.append('PHASE40F_LOCAL_PG')
    if external and env.get('GITHUB_EVENT_NAME') != 'workflow_dispatch':
        blockers.append('EXTERNAL_EVENT_MISMATCH')
    if external and minimum != 104:
        blockers.append('EXTERNAL_MINIMUM_MISMATCH')
    counts = None
    pg_passed = False
    expected_skips = []
    unexpected_skips = []
    subtests = 0
    try:
        root = ET.parse(path).getroot()
        cases = list(root.iter('testcase'))
        counts = {'tests':len(cases),'failures':0,'errors':0,'skipped':0,'passed':0}
        for c in cases:
            flags = [k for k in ('failure','error','skipped') if c.find(k) is not None]
            for k in flags: counts[{'failure':'failures','error':'errors','skipped':'skipped'}[k]] += 1
            if not flags: counts['passed'] += 1
        pg = [c for c in cases if c.get('classname')=='tests.test_phase43h_operations' and c.get('name')=='test_pg_enhanced']
        pg_passed = len(pg)==1 and not any(pg[0].find(k) is not None for k in ('failure','error','skipped'))
        suites = [root] if root.tag=='testsuite' else root.findall('testsuite')
        if not suites or any(sum(int(s.attrib[k]) for s in suites)!=counts[k] for k in ('failures','errors','skipped')):
            blockers.append('XML_COUNT_MISMATCH')
        declared = sum(int(s.attrib['tests']) for s in suites)
        delta = declared - counts['tests']
        if delta:
            # Successful subtests may be counted in the suite header but omitted as testcase elements.
            # Require corroboration from the same pytest invocation's terminal summary.
            lines = (summary or '').splitlines()
            matches = [re.search(r'^(\d+) passed(?:, (\d+) skipped)?, (\d+) subtests passed in ', line.strip(' =')) for line in lines]
            matches = [m for m in matches if m]
            if delta > 0 and len(matches)==1 and (int(matches[0][1]),int(matches[0][2] or 0),int(matches[0][3])) == (counts['passed'],counts['skipped'],delta) and rc==0:
                subtests = delta
            else:
                blockers.append('XML_COUNT_MISMATCH')
        seen = set()
        for c in cases:
            skip = c.find('skipped')
            if skip is None: continue
            key = (c.get('classname'),c.get('name'))
            item = {'classname':key[0],'name':key[1],'reason':skip.get('message')}
            if not external and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and key not in seen and LEGACY_SKIPS.get(key) is not None and LEGACY_SKIPS[key]==skip.get('message'):
                expected_skips.append(item)
            else: unexpected_skips.append(item)
            seen.add(key)
        if unexpected_skips: blockers.append('UNEXPECTED_SKIPS')
    except (OSError,ValueError,KeyError,ET.ParseError):
        blockers.append('INVALID_XML')
    passed = not blockers and rc==0 and counts is not None and counts['passed']>=minimum and not any(counts[k] for k in ('failures','errors')) and not unexpected_skips and pg_passed
    return {'phase':'4.3J.2','status':'PASS' if passed else 'BLOCKED','mode':'OFFLINE_HOSTED_REGRESSION','test_counts':counts,'subtests_passed':subtests,'expected_skips':expected_skips,'unexpected_skips':unexpected_skips,'legacy_postgres_validation_deferred':bool(expected_skips),'minimum_passed':minimum,'pytest_exit_code':rc,'postgres_test_passed':pg_passed,'blockers':blockers,'run_id':env.get('GITHUB_RUN_ID'),'event':env.get('GITHUB_EVENT_NAME'),'commit':env.get('GITHUB_SHA'),'heartbeat_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'live_authorized':False,'production_ready':False,'commercial_reporting_enabled':False,'persistent_control_scope':'GitHub workflow run history; scheduled runs only; UTC creation day; no commercial execution claims','remaining_gates':(['LEGACY_POSTGRES_REGRESSION'] if expected_skips else [])+['SCHEDULED_RUN_OBSERVATION','UNATTENDED_RECOVERY_OBSERVATION','LIVE_DASHBOARD_INTEGRATION','HISTORICAL_UNCONFIRMED_RECONCILIATION']}


def main():
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['claim','postgres','report']); p.add_argument('--exit-code',type=int,default=1); p.add_argument('--minimum',type=int,default=2543); p.add_argument('--summary',type=Path); a=p.parse_args()
    if a.action=='claim':
        evidence = {'decision':'HOLD','run_id':os.environ.get('GITHUB_RUN_ID')}
        try:
            if external_requested(os.environ):
                evidence = claim_external(J_WORKFLOW, os.environ, api)
            else:
                evidence['decision'] = claim()
        except Exception:
            evidence['reason'] = 'AUTHORIZATION_OR_HISTORY_INVALID'
        Path('phase43j-claim.json').write_text(json.dumps(evidence,indent=2)+'\n')
        print(evidence['decision'])
        return int(evidence['decision']=='HOLD')
    if a.action=='postgres':
        if check_environment(os.environ): return 1
        start_pg('.github/workflows/phase43h-operations.yml'); return 0
    eid = os.environ.get(EXECUTION_INPUT, '')
    external = bool(eid)
    if external:
        evidence = json.loads(Path('phase43j-claim.json').read_text())
        day = execution_day(J_WORKFLOW, eid).isoformat()
        if not (evidence.get('decision') == 'EXTERNAL_SCHEDULED_REGRESSION'
                and evidence.get('execution_id') == eid
                and evidence.get('scheduled_date') == day
                and evidence.get('run_id') == os.environ.get('GITHUB_RUN_ID')
                and evidence.get('head_sha') == os.environ.get('GITHUB_SHA')):
            raise ValueError('EXTERNAL_CLAIM_MISMATCH')
    report=evaluate('phase43j-tests.xml',os.environ,a.exit_code,a.minimum,a.summary.read_text() if a.summary and a.summary.is_file() else None,external=external)
    if external:
        report.update(trigger_mode='EXTERNAL_SCHEDULED',execution_id=eid,scheduled_date=day,
                      persistent_control_scope='Cloudflare D1 claim plus signed receipt and GitHub workflow history; no commercial execution claims')
    Path('phase43j-readiness-report.json').write_text(json.dumps(report,indent=2)+'\n'); print(report['status']); return int(report['status']!='PASS')

if __name__=='__main__': raise SystemExit(main())
