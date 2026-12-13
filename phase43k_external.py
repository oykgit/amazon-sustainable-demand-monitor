"""Phase 4.3K.2E.1: signed, offline external scheduling identity.

No network writes, dispatches, commercial operations or database access.
The receipt authenticates a scheduler key holder, not the network origin.
D1 one-time claims remain an independent requirement of the permanent Worker.
"""
import argparse
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import urllib.parse
from pathlib import Path

REPOSITORY = 'oykgit/amazon-sustainable-demand-monitor'
ACTOR = 'oykgit'
UTC = dt.timezone.utc
DOMAIN = 'amazon-monitor-external-v1'
SECRET = 'PHASE43_EXTERNAL_SCHEDULER_KEY'
ENABLED = 'PHASE43_EXTERNAL_SCHEDULE_ENABLED'
START = 'PHASE43_EXTERNAL_START_DATE'
EXECUTION_INPUT = 'PHASE43_EXTERNAL_EXECUTION_ID'
RECEIPT_INPUT = 'PHASE43_EXTERNAL_RECEIPT'
J_WORKFLOW = 'phase43j-regression.yml'
K_WORKFLOW = 'phase43k-diagnostic.yml'
WORKFLOWS = {
    J_WORKFLOW: (449912890, 'phase43j', dt.time(7, 23),
                 'Cloudflare scheduled regression', 'EXTERNAL_SCHEDULED_REGRESSION'),
    K_WORKFLOW: (450314865, 'phase43k', dt.time(10, 43),
                 'Cloudflare scheduled observer', 'EXTERNAL_SCHEDULED_OBSERVER'),
}
WINDOW = dt.timedelta(minutes=60)


def parse_day(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('INVALID_UTC_DATE')
    day = dt.date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError('INVALID_UTC_DATE')
    return day


def execution_id(workflow, day):
    if type(day) is not dt.date:
        raise ValueError('INVALID_UTC_DATE')
    return f'{WORKFLOWS[workflow][1]}-{day.isoformat()}'


def execution_day(workflow, value):
    prefix = WORKFLOWS[workflow][1] + '-'
    if not isinstance(value, str) or not value.startswith(prefix):
        raise ValueError('INVALID_EXTERNAL_EXECUTION_ID')
    day = parse_day(value[len(prefix):])
    if value != execution_id(workflow, day):
        raise ValueError('INVALID_EXTERNAL_EXECUTION_ID')
    return day


def run_title(workflow, day):
    return f'{WORKFLOWS[workflow][3]} - {execution_id(workflow, day)}'


def receipt_message(workflow, day):
    # The Worker must encode the exact same UTF-8 bytes, with no trailing newline.
    return '\n'.join((DOMAIN, REPOSITORY, workflow, day.isoformat(),
                      execution_id(workflow, day))).encode('utf-8')


def make_receipt(key, workflow, day):
    if not isinstance(key, str) or not re.fullmatch(r'[0-9a-f]{64}', key):
        raise ValueError('INVALID_SCHEDULER_KEY')
    return hmac.new(bytes.fromhex(key), receipt_message(workflow, day),
                    hashlib.sha256).hexdigest()


def verify_receipt(key, workflow, day, receipt):
    if not isinstance(receipt, str) or not re.fullmatch(r'[0-9a-f]{64}', receipt):
        return False
    try:
        return hmac.compare_digest(make_receipt(key, workflow, day), receipt)
    except (ValueError, KeyError, TypeError):
        return False


def external_requested(env):
    return bool(env.get(EXECUTION_INPUT) or env.get(RECEIPT_INPUT))


def activation_day(env):
    if env.get(ENABLED) != 'true':
        raise ValueError('EXTERNAL_SCHEDULING_SUSPENDED')
    if env.get('GITHUB_REPOSITORY') != REPOSITORY:
        raise ValueError('REPOSITORY_MISMATCH')
    if not re.fullmatch(r'[0-9a-f]{64}', env.get(SECRET, '')):
        raise ValueError('INVALID_SCHEDULER_KEY')
    return parse_day(env.get(START))


def valid_run(workflow, day, run):
    """Strict metadata and bounded UTC execution window, not a proof of receipt."""
    try:
        created = dt.datetime.fromisoformat(run['created_at'].replace('Z', '+00:00'))
        if created.tzinfo is None:
            return False
        created = created.astimezone(UTC)
        due = dt.datetime.combine(day, WORKFLOWS[workflow][2], tzinfo=UTC)
        return (
            type(run['id']) is int and run['id'] > 0
            and type(run['workflow_id']) is int
            and run['workflow_id'] == WORKFLOWS[workflow][0]
            and run['event'] == 'workflow_dispatch'
            and type(run['run_attempt']) is int and run['run_attempt'] == 1
            and run['head_branch'] == 'main'
            and re.fullmatch(r'[0-9a-f]{40}', run['head_sha']) is not None
            and run['display_title'] == run_title(workflow, day)
            and run['actor']['login'] == ACTOR
            and run['triggering_actor']['login'] == ACTOR
            and run['repository']['full_name'] == REPOSITORY
            and run['head_repository']['full_name'] == REPOSITORY
            and due <= created < due + WINDOW
        )
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return False


def matching_runs(workflow, day, runs):
    return [r for r in runs if r.get('display_title') == run_title(workflow, day)]


def native_conflict(day, runs):
    # Any native event in the external period is a cutover conflict, even if skipped.
    return any(r.get('event') == 'schedule' and
               str(r.get('created_at', ''))[:10] == day.isoformat() for r in runs)


def complete_history(data):
    rows = data.get('workflow_runs')
    complete = (isinstance(rows, list) and all(isinstance(r, dict) for r in rows)
                and type(data.get('total_count')) is int
                and data['total_count'] == len(rows))
    return rows if isinstance(rows, list) else [], complete


def history_query(day):
    # Include native events and manual dispatches so a conflicting cutover is detectable.
    return urllib.parse.urlencode({'created': day.isoformat(), 'per_page': 100})


def claim_external(workflow, env, read_api):
    start = activation_day(env)
    eid = env.get(EXECUTION_INPUT, '')
    receipt = env.get(RECEIPT_INPUT, '')
    day = execution_day(workflow, eid)
    if day < start or not verify_receipt(env[SECRET], workflow, day, receipt):
        raise ValueError('INVALID_EXTERNAL_AUTHORIZATION')
    if env.get('GITHUB_EVENT_NAME') != 'workflow_dispatch' or env.get('GITHUB_RUN_ATTEMPT') != '1':
        raise ValueError('INVALID_EXTERNAL_EVENT_OR_ATTEMPT')
    run_id = int(env['GITHUB_RUN_ID'])
    current = read_api('runs/' + str(run_id))
    if not valid_run(workflow, day, current) or current['id'] != run_id or current['head_sha'] != env.get('GITHUB_SHA'):
        raise ValueError('INVALID_EXTERNAL_RUN')
    data = read_api(f'workflows/{WORKFLOWS[workflow][0]}/runs?{history_query(day)}')
    rows, complete = complete_history(data)
    candidates = matching_runs(workflow, day, rows) if complete else []
    if (not complete or native_conflict(day, rows) or len(candidates) != 1
            or candidates[0].get('id') != run_id or not valid_run(workflow, day, candidates[0])
            or candidates[0].get('head_sha') != current['head_sha']):
        raise ValueError('EXTERNAL_HISTORY_CONFLICT_OR_INCOMPLETE')
    return {
        'decision': WORKFLOWS[workflow][4], 'run_id': str(run_id),
        'execution_id': eid, 'scheduled_date': day.isoformat(),
        'workflow_name': workflow, 'event': 'workflow_dispatch',
        'head_sha': current['head_sha'], 'receipt': receipt,
        'receipt_protocol': DOMAIN,
    }


def claim_matches(workflow, day, claim, run, env):
    try:
        return (day >= activation_day(env) and valid_run(workflow, day, run)
                and claim.get('decision') == WORKFLOWS[workflow][4]
                and claim.get('run_id') == str(run['id'])
                and claim.get('execution_id') == execution_id(workflow, day)
                and claim.get('scheduled_date') == day.isoformat()
                and claim.get('workflow_name') == workflow
                and claim.get('event') == 'workflow_dispatch'
                and claim.get('head_sha') == run['head_sha']
                and claim.get('receipt_protocol') == DOMAIN
                and verify_receipt(env.get(SECRET, ''), workflow, day, claim.get('receipt')))
    except (ValueError, TypeError, KeyError, AttributeError):
        return False


def classify_external(day, runs, complete=True):
    if not complete:
        return 'HISTORY_INCOMPLETE', None
    if native_conflict(day, runs):
        return 'NATIVE_SCHEDULE_CONFLICT', None
    candidates = matching_runs(J_WORKFLOW, day, runs)
    if not candidates:
        return 'MISSED', None
    if len(candidates) != 1:
        return 'DUPLICATE_HISTORY_REVIEW', None
    run = candidates[0]
    if run.get('run_attempt') != 1:
        return 'RERUN_REVIEW', run
    if not valid_run(J_WORKFLOW, day, run):
        return 'EXTERNAL_RUN_INVALID', run
    if run.get('status') != 'completed':
        return 'IN_PROGRESS', run
    if run.get('conclusion') != 'success':
        return 'FAILED_OR_UNCERTAIN', run
    return 'EVIDENCE_REQUIRED', run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['claim-observer'])
    parser.parse_args()
    # Import only in CLI; the shared receipt and history helpers remain standalone.
    from phase43j_control import api
    env = os.environ
    evidence = {'decision': 'MANUAL_OBSERVER', 'run_id': env.get('GITHUB_RUN_ID')}
    if external_requested(env):
        try:
            evidence = claim_external(K_WORKFLOW, env, api)
        except Exception:
            # Never print the receipt, token, or key on failure.
            evidence = {'decision': 'HOLD', 'run_id': env.get('GITHUB_RUN_ID'),
                        'reason': 'EXTERNAL_AUTHORIZATION_OR_HISTORY_INVALID'}
    Path('phase43k-claim.json').write_text(json.dumps(evidence, indent=2) + '\n')
    print(evidence['decision'])
    return int(evidence['decision'] == 'HOLD')


if __name__ == '__main__':
    raise SystemExit(main())
