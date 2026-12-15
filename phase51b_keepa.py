"""Offline Keepa Product Finder contract. No live transport in this phase."""
import argparse
import hashlib
import json
import re
from pathlib import Path

MAX_BYTES = 262144
LIMIT = 50
DOMAIN = 2
ENDPOINT = 'https://api.keepa.com/query'


def selection():
    return {'page': 0, 'perPage': LIMIT, 'productType': 0,
            'current_NEW_gte': 800, 'current_NEW_lte': 3500,
            'isHazMat': False, 'isAdultProduct': False,
            'singleVariation': True, 'sort': [['current_SALES', 'asc']]}


def normalize(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError('RESPONSE_TOO_LARGE')
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get('error') is not None:
        raise ValueError('PROVIDER_ERROR_OR_INVALID_ENVELOPE')
    rows = data.get('asinList')
    total = data.get('totalResults')
    if not isinstance(rows, list) or len(rows) > LIMIT:
        raise ValueError('INVALID_ASIN_LIST')
    if type(total) is not int or total < len(rows):
        raise ValueError('INVALID_TOTAL_RESULTS')
    tokens = data.get('tokensLeft')
    if tokens is not None and type(tokens) is not int:
        raise ValueError('INVALID_TOKEN_BALANCE')
    consumed = data.get('tokensConsumed')
    if consumed is not None and (type(consumed) is not int or consumed < 0):
        raise ValueError('INVALID_TOKEN_COST')
    seen = set(); invalid = 0; duplicates = 0
    for asin in rows:
        if not isinstance(asin, str) or not re.fullmatch(r'[A-Z0-9]{10}', asin):
            invalid += 1
        elif asin in seen:
            duplicates += 1
        else:
            seen.add(asin)
    return {'products': [{'asin': a, 'marketplace': 'Amazon UK',
                          'status': 'PENDING_CLASSIFICATION', 'ingestible': None,
                          'title': None, 'evidence_kind': 'SIMULATED',
                          'verified_opportunity': False, 'commercial_eligible': False}
                         for a in sorted(seen)],
            'total_results_reported': total, 'invalid_rows': invalid,
            'duplicate_rows': duplicates, 'unique_asins': len(seen),
            'simulated_tokens_left': tokens, 'simulated_tokens_consumed': consumed,
            'source_sha256': hashlib.sha256(raw).hexdigest()}


def run(mode, fixture):
    report = {'phase': '5.1B.1', 'status': 'BLOCKED', 'mode': mode,
              'endpoint': ENDPOINT, 'domain': DOMAIN, 'selection': selection(),
              'network_attempts': 0, 'actual_tokens_consumed': 0,
              'paid_calls_authorized': 0, 'database_writes': 0, 'emails_sent': 0,
              'orders_placed': 0, 'verified_live_opportunities': 0,
              'production_ready': False, 'purchases_enabled': False,
              'commercial_reporting_enabled': False, 'live_transport_implemented': False}
    if mode != 'offline':
        report['reason'] = 'LIVE_TRANSPORT_NOT_IMPLEMENTED'; return report
    try:
        with fixture.open('rb') as f:
            report.update(normalize(f.read(MAX_BYTES + 1)))
    except (OSError, ValueError, TypeError, UnicodeError):
        report['status'] = 'INVALID_FIXTURE'; return report
    report['status'] = 'OFFLINE_KEEPA_CONTRACT_READY'
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--mode', choices=['offline', 'live'], default='offline')
    p.add_argument('--fixture', type=Path, default=Path('fixtures/phase51b/finder.json'))
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); r = run(a.mode, a.fixture)
    a.output.write_text(json.dumps(r, indent=2)+'\n'); print(r['status'])
    return int(r['status'] != 'OFFLINE_KEEPA_CONTRACT_READY')

if __name__ == '__main__':
    raise SystemExit(main())
