"""Read-only GitHub Actions observer. Never reruns jobs or contacts commercial providers."""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from phase43i_readiness import check_environment
from phase43j_control import evaluate
from phase43k_external import (J_WORKFLOW, ENABLED, SECRET, START, RECEIPT_INPUT,
    activation_day, claim_matches, classify_external, complete_history,
    execution_day, history_query)

UTC = dt.timezone.utc
WORKFLOW = 'phase43j-regression.yml'
TRANSIENT = {429, 500, 502, 503, 504}


def due_days(now, start):
    if now.tzinfo is None:
        raise ValueError('UTC-aware time required')
    now = now.astimezone(UTC)
    # Allow more than three hours for the 07:23 scheduled execution.
    end = now.date() if now.time() >= dt.time(10, 43) else now.date() - dt.timedelta(days=1)
    first = max(start, end - dt.timedelta(days=1))
    return [first + dt.timedelta(days=i) for i in range(max(0, (end-first).days+1))]


def classify(day, runs, complete=True):
    if not complete:
        return 'HISTORY_INCOMPLETE', None
    candidates = [r for r in runs if r.get('event') == 'schedule' and str(r.get('created_at',''))[:10] == day.isoformat()]
    if not candidates:
        return 'MISSED', None
    if len(candidates) != 1:
        return 'DUPLICATE_HISTORY_REVIEW', None
    r = candidates[0]
    if r.get('run_attempt') != 1:
        return 'RERUN_REVIEW', r
    if r.get('status') != 'completed':
        return 'IN_PROGRESS', r
    if r.get('conclusion') != 'success':
        return 'FAILED_OR_UNCERTAIN', r
    return 'EVIDENCE_REQUIRED', r


def bounded_read(operation, events, sleep=time.sleep):
    for attempt in range(3):
        try:
            return operation()
        except urllib.error.HTTPError as exc:
            if exc.code not in TRANSIENT or attempt == 2:
                raise
            delay = (30, 60)[attempt]
            # Never retry sooner than an explicit server request; stop rather than exceed our bound.
            header = exc.headers.get('Retry-After') if exc.headers else None
            if header is not None and (not header.isdecimal() or int(header) > delay):
                raise
            events.append({'attempt':attempt+1,'http_status':exc.code,'delay_seconds':delay,'scope':'GITHUB_READ_ONLY'})
            sleep(delay)
    raise AssertionError('unreachable')


def history(repo, token, day, events):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo) or not token:
        raise ValueError('GitHub context unavailable')
    query = urllib.parse.urlencode({'event':'schedule','created':day.isoformat(),'per_page':100})
    url = f'https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW}/runs?{query}'
    def request():
        req = urllib.request.Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
        with urllib.request.urlopen(req,timeout=30) as response:
            return json.load(response)
    data = bounded_read(request,events)
    rows = data['workflow_runs']
    return rows, data['total_count'] == len(rows)


def external_history(repo, token, day, events):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo) or not token:
        raise ValueError('GitHub context unavailable')
    url = f'https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW}/runs?{history_query(day)}'
    def request():
        req = urllib.request.Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
        with urllib.request.urlopen(req,timeout=30) as response:
            data = json.load(response)
            if 'rel="next"' in (response.headers.get('Link') or ''):
                raise ValueError('INCOMPLETE_EXTERNAL_HISTORY')
            return data
    return complete_history(bounded_read(request,events))


def verify_evidence(folder, run, env):
    folder = Path(folder)
    report = json.loads((folder/'phase43j-readiness-report.json').read_text())
    claim = json.loads((folder/'phase43j-claim.json').read_text())
    rid = str(run['id'])
    if not (report.get('run_id') == rid and claim.get('run_id') == rid and claim.get('decision') == 'SCHEDULED_REGRESSION' and report.get('event') == 'schedule' and report.get('commit') == run.get('head_sha')):
        return False
    if any(report.get(k) is not False for k in ('live_authorized','production_ready','commercial_reporting_enabled')):
        return False
    replay = evaluate(folder/'phase43j-tests.xml',dict(env,GITHUB_EVENT_NAME='schedule'),report.get('pytest_exit_code'),104,(folder/'phase43j-pytest.log').read_text())
    keys = ('status','test_counts','subtests_passed','postgres_test_passed','expected_skips','unexpected_skips','blockers','pytest_exit_code','minimum_passed')
    return replay['status']=='PASS' and all(report.get(k)==replay[k] for k in keys)


def verify_external_evidence(folder, run, env):
    folder = Path(folder)
    report = json.loads((folder/'phase43j-readiness-report.json').read_text())
    claim = json.loads((folder/'phase43j-claim.json').read_text())
    day = execution_day(J_WORKFLOW, claim.get('execution_id'))
    rid = str(run['id'])
    if not claim_matches(J_WORKFLOW, day, claim, run, env):
        return False
    if not (report.get('run_id') == rid and report.get('event') == 'workflow_dispatch'
            and report.get('commit') == run.get('head_sha')
            and report.get('trigger_mode') == 'EXTERNAL_SCHEDULED'
            and report.get('execution_id') == claim['execution_id']
            and report.get('scheduled_date') == day.isoformat()):
        return False
    if any(report.get(k) is not False for k in ('live_authorized','production_ready','commercial_reporting_enabled')):
        return False
    clean = {k:v for k,v in env.items() if k not in (SECRET, RECEIPT_INPUT)}
    replay = evaluate(folder/'phase43j-tests.xml',dict(clean,GITHUB_EVENT_NAME='workflow_dispatch'),
                      report.get('pytest_exit_code'),104,(folder/'phase43j-pytest.log').read_text(),external=True)
    keys = ('status','test_counts','subtests_passed','postgres_test_passed','expected_skips','unexpected_skips','blockers','pytest_exit_code','minimum_passed')
    return replay['status']=='PASS' and all(report.get(k)==replay[k] for k in keys)


def download_and_verify_external(repo, run, env):
    rid = str(int(run['id']))
    with tempfile.TemporaryDirectory() as tmp:
        # Do not pass the signing key to the gh subprocess.
        clean = {k:v for k,v in os.environ.items() if k not in (SECRET, RECEIPT_INPUT)}
        subprocess.run(['gh','run','download',rid,'--repo',repo,'--name','phase43j-regression-evidence','--dir',tmp],check=True,timeout=120,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=clean)
        return verify_external_evidence(tmp,run,env)


def download_and_verify(repo, run, env):
    rid = str(int(run['id']))
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['gh','run','download',rid,'--repo',repo,'--name','phase43j-regression-evidence','--dir',tmp],check=True,timeout=120,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return verify_evidence(tmp,run,env)


def observe(now, start, env, get_history=history, verify=download_and_verify, classify_run=classify):
    safety_env = {k:v for k,v in env.items() if k not in (SECRET, RECEIPT_INPUT)}
    if check_environment(safety_env) or env.get('PHASE40F_LOCAL_PG') != '1':
        raise ValueError('Unsafe observer environment')
    events, days = [], []
    for day in due_days(now,start):
        row = {'day_utc':day.isoformat(),'run_id':None}
        try:
            runs, complete = get_history(env['GITHUB_REPOSITORY'],env['GH_TOKEN'],day,events)
            status, run = classify_run(day,runs,complete)
            if run is not None:
                row['run_id'] = str(run['id'])
            if status == 'EVIDENCE_REQUIRED':
                status = 'VERIFIED_SCHEDULED_PASS' if verify(env['GITHUB_REPOSITORY'],run,env) else 'EVIDENCE_INVALID'
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
            status = 'OBSERVATION_UNAVAILABLE'
        row['status'] = status
        days.append(row)
    state = 'WAITING_FOR_FIRST_DUE_RUN' if not days else ('PASS' if all(r['status']=='VERIFIED_SCHEDULED_PASS' for r in days) else 'REVIEW_REQUIRED')
    return {'phase':'4.3K','status':state,'observed_at_utc':now.astimezone(UTC).isoformat(),'activation_date_utc':start.isoformat(),'days':days,'github_read_retries':events,'actual_scheduled_pass_observed':any(r['status']=='VERIFIED_SCHEDULED_PASS' for r in days),'actual_read_retry_observed':bool(events),'recovery_scope':'GitHub read-only API retry; no job replay','legacy_postgres_validation_deferred':True,'historical_production_reconciliation_performed':False,'live_authorized':False,'production_ready':False,'commercial_reporting_enabled':False}


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--start',required=True); args=parser.parse_args()
    if os.environ.get(ENABLED) == 'true':
        start = activation_day(os.environ)
        result = observe(dt.datetime.now(UTC),start,os.environ,
                         get_history=external_history,verify=download_and_verify_external,
                         classify_run=classify_external)
        result.update(scheduler_source='CLOUDFLARE_EXTERNAL',external_start_date_utc=start.isoformat(),
                      historical_native_gap_reconciled=False)
    else:
        result=observe(dt.datetime.now(UTC),dt.date.fromisoformat(args.start),os.environ)
    Path('phase43k-observation-report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['status'])
    return int(result['status']=='REVIEW_REQUIRED')

if __name__=='__main__': raise SystemExit(main())
