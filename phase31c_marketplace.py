"""Offline marketplace routing and observation validation; no network or writes."""
import json
from collections import Counter
from phase31a_providers import plan, PROVIDERS, MODES
from phase31b_catalogue import identify, normalize_row, MAX_ROWS

MARKETS = {'UK': ('amazon.co.uk', 'GBP'), 'IE': ('amazon.ie', 'EUR')}
AVAILABILITY = frozenset({'IN_STOCK', 'OUT_OF_STOCK', 'UNKNOWN'})


def route(provider, market, capability, engine):
    p = plan(provider, market, capability, engine, environ={})
    domain, currency = MARKETS[market]
    return dict(p, domain=domain, currency=currency,
                route_allowed=p['status']=='SYNTHETIC_CONTRACT_ONLY')


def process(rows, *, provider='synthetic', engine='RESELLING'):
    if provider != 'synthetic' or engine not in MODES:
        raise ValueError('OFFLINE_ONLY')
    if type(rows) is not list or len(rows)>MAX_ROWS:
        raise ValueError('INVALID_BATCH')
    accepted = {m: [] for m in MARKETS}
    availability = {m: Counter() for m in MARKETS}
    invalid = Counter()
    seen = set()
    duplicates = 0
    for row in rows:
        if type(row) is not dict or set(row)!={'catalogue','domain','currency','availability'}:
            invalid['INVALID_ENVELOPE']+=1; continue
        try:
            normalized = normalize_row(row['catalogue'])
        except (ValueError, TypeError):
            invalid['INVALID_CATALOGUE']+=1; continue
        market=normalized['marketplace']
        domain,currency=MARKETS[market]
        if row['domain']!=domain or row['currency']!=currency:
            invalid['MARKET_CONTEXT_MISMATCH']+=1; continue
        av=row['availability']
        if type(av) is not str or av not in AVAILABILITY:
            invalid['INVALID_AVAILABILITY']+=1; continue
        key=(tuple(normalized.values()),av)
        if key in seen:
            duplicates+=1; continue
        seen.add(key)
        accepted[market].append(row['catalogue'])
        availability[market][av]+=1
    results={}
    for market in MARKETS:
        r=identify(accepted[market],provider=provider,engine=engine)
        results[market]=dict(domain=MARKETS[market][0],currency=MARKETS[market][1],
            observations=len(accepted[market]), availability=dict(availability[market]),
            catalogue_unique=r['unique_records'], catalogue_counts=r['counts'],
            catalogue_duplicates_removed=r['duplicates_removed'], availability_verified=False)
    return dict(phase='3.1C',mode='SYNTHETIC_OFFLINE_ONLY',status='COMPLETE',engine=engine,
        input_count=len(rows),invalid_count=sum(invalid.values()),invalid_reasons=dict(invalid),
        duplicates_removed=duplicates,markets=results,network_requests=0,paid_calls=0,
        database_writes=0,live_authorized=False,purchases_enabled=False,verified_opportunities=0,
        cross_market_identity_verified=False,fx_verified=False)


def demo():
    base=dict(marketplace='UK',asin='B000TEST01',gtin='4006381333931',brand='Fixture',model='X1',variant='Blue',pack_count=1)
    uk=dict(catalogue=base,domain='amazon.co.uk',currency='GBP',availability='IN_STOCK')
    ie=dict(catalogue=dict(base,marketplace='IE'),domain='amazon.ie',currency='EUR',availability='UNKNOWN')
    report=process([uk,dict(uk),ie,dict(uk,availability='OUT_OF_STOCK'),dict(ie,currency='GBP'),dict(ie,availability='maybe')])
    report['routes']=[route(p,m,'catalogue','RESELLING') for p in PROVIDERS for m in MARKETS]
    return report

if __name__=='__main__':
    print(json.dumps(demo(),indent=2))
