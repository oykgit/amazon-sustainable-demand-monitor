"""Retired legacy Keepa preview: never transmits or spends API tokens.

All future live requests must go through the separately approved shared
commissioning ledger. Configuration flags and injected openers cannot bypass
this retirement. The legacy signature is retained for compatibility.
"""
import re
from datetime import datetime, timezone

ASIN = re.compile(r'^[A-Z0-9]{10}$')


def preview_keepa(asin, market='UK', environ=None, opener=None):
    asin = str(asin).strip().upper()
    if not ASIN.fullmatch(asin):
        status = 'INVALID_ASIN'
    elif market != 'UK':
        status = 'UNSUPPORTED_MARKET'
    else:
        status = 'LIVE_DISABLED'
    return {
        'mode': 'LEGACY_KEEPA_PREVIEW_RETIRED',
        'status': status,
        'provider': 'Keepa',
        'asin': asin,
        'market': market,
        'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
        'network_requests': 0,
        'database_writes': 0,
        'purchases_enabled': False,
        'amazon_sales_verified': False,
        'historical_demand_verified': False,
        'http_status': None,
        'note': 'Legacy preview retired. No network request is permitted; shared-ledger live commissioning requires separate approval.',
    }
