"""Phase 4.3H: bounded delivery recovery, read-only health and synthetic reporting.
No live marketplace requests, purchases, or changes to uncertain email claims.
"""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
import os
import sys
import time

PREFIX = 'SYNTHETIC OFFLINE ONLY. No verified opportunities, no purchasing, no live provider refresh.'
STATES = ('PENDING','CLAIMED','ACCEPTED','UNCONFIRMED')
RETRY_HTTP = {500,502,503,504,429}
PHASES = ('4.3A','4.3B','4.3C','4.3D','4.3E','4.3F','4.3G')
SAFETY = dict(network_requests=0, paid_calls=0, database_writes=0, verified_opportunities=0,
              live_authorized=False, purchases_enabled=False, production_ready=False)


def iso_day(value):
    if type(value) is not str:
        raise ValueError('INVALID_DAY')
    d = date.fromisoformat(value)
    if d.isoformat() != value:
        raise ValueError('INVALID_DAY')
    return d


def operational_health(c, today, window=14):
    """SELECT-only ledger inspection. History before the first snapshot is unknown."""
    from phase42_permanent import row_values, query, unpack
    end = iso_day(today)
    if type(window) is not int or not 1 <= window <= 90:
        raise ValueError('INVALID_WINDOW')
    first,last = row_values(query(c,'SELECT MIN(day), MAX(day) FROM phase42_operational.snapshots').fetchone())
    if (first is None) != (last is None):
        raise ValueError('INVALID_HISTORY')
    start = max(end-timedelta(days=window-1),iso_day(first)) if first is not None else None
    if last is not None and (iso_day(last)>end or iso_day(first)>iso_day(last)):
        raise ValueError('CLOCK_REGRESSION')
    days = set()
    if start is not None:
        for row in query(c,'SELECT day,fingerprint,payload FROM phase42_operational.snapshots WHERE day >= %s AND day <= %s ORDER BY day',(start.isoformat(),today)).fetchall():
            d,_ = unpack(row)
            if not start<=iso_day(d)<=end or d in days:
                raise ValueError('INVALID_HISTORY')
            days.add(d)
    missing = [] if start is None else [(start+timedelta(days=i)).isoformat() for i in range((end-start).days) if (start+timedelta(days=i)).isoformat() not in days]
    states = dict.fromkeys(STATES,0)
    for row in query(c,'SELECT state,COUNT(*) FROM phase42_operational.outbox GROUP BY state').fetchall():
        state,n=row_values(row)
        if state not in states or type(n) is not int or n<0: raise ValueError('INVALID_LEDGER')
        states[state]=n
    overdue = row_values(query(c,'SELECT COUNT(*) FROM phase42_operational.tasks WHERE due <= %s',(today,)).fetchone())[0]
    budget = query(c,'SELECT used FROM phase42_operational.daily_check_budget WHERE day=%s',(today,)).fetchone()
    used = row_values(budget)[0] if budget is not None else None
    if used is not None and (type(used) is not int or not 0<=used<=5): raise ValueError('INVALID_BUDGET')
    return dict(as_of_utc=today, window_start=start.isoformat() if start else None,
                first_snapshot=first, latest_snapshot=last, observed_days=len(days),
                missing_completed_days=missing, today_observed=today in days,
                history_known=first is not None, ledger_counts=states,
                reconciliation_required=states['CLAIMED']+states['UNCONFIRMED'],
                overdue_tasks=overdue, daily_checks_used=used,
                daily_checks_remaining=5-used if used is not None else None,
                history_backfilled=False)


def count_lines(counts):
    if not isinstance(counts,dict) or any(type(v) is not int or v<0 or k not in ('Rejected','Review') for k,v in counts.items()):
        raise ValueError('INVALID_DECISIONS')
    return '\n'.join(f'{k}: {counts.get(k,0)}' for k in ('Rejected','Review'))


def format_report(kind, period, payload, health):
    """Format newly enqueued reports only; never modify a previous outbox body."""
    lines=[PREFIX,'']
    if kind=='daily':
        iso_day(period)
        if payload['day']!=period: raise ValueError('PERIOD_MISMATCH')
        lines += [f'Daily synthetic research summary — {period} UTC',count_lines(payload['decisions'])]
    elif kind=='weekly':
        start=iso_day(period); days=payload['days']; missing=payload['missing_days']
        if type(days) is not list or len(set(days))!=len(days) or any(not start<=iso_day(d)<start+timedelta(days=7) for d in days) or type(missing) is not int or missing!=7-len(days):
            raise ValueError('INVALID_WEEK')
        lines += [f'Weekly synthetic summary — {period} to {(start+timedelta(days=6)).isoformat()} UTC',
                  f'Observed dates: {len(days)} of 7', 'Dates observed: '+(', '.join(days) or 'none'),
                  'Dates missing: '+(', '.join((start+timedelta(days=i)).isoformat() for i in range(7) if (start+timedelta(days=i)).isoformat() not in days) or 'none'),
                  'Decision occurrences (not distinct products):',count_lines(payload['decision_occurrences'])]
    elif kind=='system':
        if not isinstance(payload,list) or any(not isinstance(x,str) or not x or len(x)>200 or '\n' in x for x in payload): raise ValueError('INVALID_GATES')
        lines += ['System readiness — synthetic research only','Outstanding gates:']+['- '+x for x in payload]
    else: raise ValueError('UNKNOWN_REPORT_KIND')
    lines += ['', 'Operational health at report generation (before new reports are queued):',
              'Completed observation dates missing in monitored window: '+(', '.join(health['missing_completed_days']) or ('none' if health['history_known'] else 'unknown')),
              'Ledger reconciliation required: '+str(health['reconciliation_required']),
              'Pending reports: '+str(health['ledger_counts']['PENDING']),
              'Daily checks used: '+(str(health['daily_checks_used'])+'/5' if health['daily_checks_used'] is not None else 'unknown'),
              'Overdue synthetic tasks: '+str(health['overdue_tasks']), '',
              'Commercial alerts: withheld. No authenticated marketplace, supplier, compliance or seller-account evidence.',
              'Next action: review missing observation dates; investigate CLAIMED/UNCONFIRMED delivery records without resending; wait for authorized evidence before commercial decisions.']
    return '\n'.join(lines)


def temporary_preflight(result):
    """Only a worker-confirmed, pre-send transient failure permits automatic retry."""
    if not isinstance(result,dict) or result.get('http_status')!=503 or result.get('status')!='PREFLIGHT_FAILED': return False
    d=result.get('diagnostic')
    if not isinstance(d,dict) or d.get('email_sent') is not False or result.get('email') not in (None,[]): return False
    checks=[d.get(k,{}) for k in ('account','senders')]
    if any(not isinstance(x,dict) for x in checks): return False
    # Never retry authentication, configuration or ambiguous provider responses.
    if any(x.get('category') not in ('PASS','NOT_RUN','RATE_LIMIT','HTTP_ERROR') for x in checks): return False
    return any(x.get('http_status') in RETRY_HTTP and x.get('category') in ('RATE_LIMIT','HTTP_ERROR') for x in checks)


def recover_delivery(env, *, invoke=None, sleep=time.sleep):
    """At most 3 attempts, only on the explicit worker preflight contract."""
    if env.get('PHASE42_RENDER_DELIVERY_ENABLED')!='true': return dict(status='DISABLED',attempts=0,success=True)
    if invoke is None:
        from phase42_render_trigger import trigger
        invoke=trigger
    for i in range(3):
        try: result=invoke(env,'deliver')
        except Exception: return dict(status='TRIGGER_UNCONFIRMED_CHECK_LEDGER',attempts=i+1,success=False)
        if isinstance(result,dict) and result.get('http_status')==200 and result.get('status')=='COMPLETE':
            states=result.get('email')
            if isinstance(states,list) and 1<=len(states)<=3 and all(s=='ACCEPTED' for s in states[:-1]) and states[-1] in ('ACCEPTED','EMPTY'):
                return dict(status='COMPLETE',attempts=i+1,success=True,accepted=states.count('ACCEPTED'),queue_exhausted=states[-1]=='EMPTY')
        if not temporary_preflight(result):
            return dict(status='STOPPED_CHECK_LEDGER_OR_CONFIGURATION',attempts=i+1,success=False)
        if i<2: sleep((30,60)[i])
    return dict(status='PREFLIGHT_RETRY_EXHAUSTED',attempts=3,success=False)


def expanded_preview():
    """Run archived synthetic fixtures, separately from current operational observations."""
    from phase43a_foundation import report as a
    from phase43b_strategy import report as b
    from phase43c_suppliers import report as c
    from phase43d_development import report as d
    from phase43e_finance import report as e
    from phase43f_launch import report as f
    from phase43g_performance import report as g
    result=[]
    for phase,fn in zip(PHASES,(a,b,c,d,e,f,g)):
        r=fn()
        if r.get('phase')!=phase or r.get('mode')!='SYNTHETIC_OFFLINE_ONLY' or any(r.get(k)!=v or type(r.get(k)) is not type(v) for k,v in SAFETY.items()):
            raise ValueError('UNSAFE_PREVIEW')
        counts=r['example_counts'] if phase=='4.3A' else r['counts']
        if not isinstance(counts,dict) or any(type(n) is not int or n<0 for n in counts.values()): raise ValueError('INVALID_PREVIEW_COUNTS')
        result.append(dict(phase=phase,counts=counts,remaining_gates=r['remaining_gates']))
    return result


def report():
    return dict(phase='4.3H',mode='SYNTHETIC_OFFLINE_ONLY',fixture_summaries=expanded_preview(),
                recovery_policy=dict(attempts=3,delays_seconds=[30,60],retry_only='EXPLICIT_TRANSIENT_PREFLIGHT_FAILURE',uncertain_claims_reset=False),
                commercial_alerts_enabled=False,history_backfill_enabled=False,
                remaining_gates=['HOSTED_REGRESSION','STAGED_SCHEDULER_DEPLOYMENT','UNATTENDED_RECOVERY_OBSERVATION','LIVE_COMMERCIAL_REPORTING_AND_DASHBOARD_INTEGRATION','HISTORICAL_UNCONFIRMED_RECONCILIATION'],**SAFETY)

if __name__=='__main__':
    if sys.argv[1:]==['deliver']:
        r=recover_delivery(os.environ); print(json.dumps(r,indent=2)); sys.exit(0 if r['success'] else 1)
    if sys.argv[1:]: raise SystemExit('INVALID_COMMAND')
    print(json.dumps(report(),indent=2,allow_nan=False))
