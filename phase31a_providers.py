"""Phase 3.1A: offline capability planning, not a live transport or authorization."""
import json
from dataclasses import dataclass
from typing import FrozenSet
from provider_readiness import readiness
from keepa_provider_contract import status as keepa_status

@dataclass(frozen=True)
class Provider:
    markets: FrozenSet[str]
    capabilities: FrozenSet[str]
    paid: bool

# These are local contract scopes, not claims about provider coverage or permissions.
PROVIDERS = {
    'synthetic': Provider(frozenset({'UK','IE'}), frozenset({'catalogue','offers','history','discovery'}), False),
    'authorized_feed': Provider(frozenset({'UK','IE'}), frozenset({'offers'}), False),
    'keepa': Provider(frozenset({'UK'}), frozenset({'catalogue','offers','history'}), True),
    'amazon_official': Provider(frozenset(), frozenset(), False),
    'dataforseo': Provider(frozenset(), frozenset(), True),
}
CAPABILITIES = frozenset({'catalogue','offers','history','discovery'})
MODES = frozenset({'RESELLING','FBA_LAUNCH'})

def plan(provider, market, capability, engine, *, environ=None):
    if provider not in PROVIDERS or market not in ('UK','IE') or capability not in CAPABILITIES or engine not in MODES:
        raise ValueError('INVALID_PLAN_INPUT')
    p = PROVIDERS[provider]
    result = dict(provider=provider, market=market, capability=capability, engine=engine,
                  paid_provider=p.paid, live_authorized=False, network_requests=0,
                  paid_calls=0, database_writes=0, purchases_enabled=False,
                  historical_demand_verified=False, amazon_sales_verified=False)
    if market not in p.markets or capability not in p.capabilities:
        result['status']='UNVERIFIED_SCOPE'
    elif provider == 'synthetic':
        result['status']='SYNTHETIC_CONTRACT_ONLY'
    elif provider == 'keepa':
        result['status']='PAID_ACCESS_DISABLED'
        result['credentials_configured']=readiness('Keepa', environ)['credentials_configured']
        result['existing_contract_network_enabled']=keepa_status()['network_enabled']
    else:
        result['status']='PERMISSION_REVIEW_REQUIRED'
    return result

def report():
    plans = [plan(p,m,c,e,environ={}) for p in PROVIDERS for m in ('UK','IE') for c in sorted(CAPABILITIES) for e in sorted(MODES)]
    counts = {}
    for row in plans:
        counts[row['status']] = counts.get(row['status'],0)+1
    return {'phase':'3.1A','mode':'OFFLINE_PROVIDER_PLANNING','status':'PASS',
            'plans_evaluated':len(plans),'counts':counts,'live_authorized':False,
            'network_requests':0,'paid_calls':0,'database_writes':0,'purchases_enabled':False,
            'verified_opportunities':0,'plans':plans}

if __name__ == '__main__':
    print(json.dumps(report(), indent=2))
