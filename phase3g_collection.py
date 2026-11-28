"""Scheduled synthetic collection rehearsal. No live transport, secrets or persistent DB."""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from phase3c_browse import search_request, summarize_fixture, classify_status, MARKETS
from phase3d_matching import compare_fixture
from phase3e_storage import FixtureStore


def run_rehearsal(*, attempt_budget=8, max_attempts=3, simulate_retry=False):
    if type(attempt_budget) is not int or not 1 <= attempt_budget <= 20:
        raise ValueError('INVALID_BUDGET')
    if type(max_attempts) is not int or not 1 <= max_attempts <= 3:
        raise ValueError('INVALID_RETRY_LIMIT')
    if type(simulate_retry) is not bool:
        raise ValueError('INVALID_SCENARIO')
    counts = dict(STRUCTURED_MATCH_CANDIDATE=0, REVIEW_REQUIRED=0, REJECT_CONFLICT=0)
    audit = []
    attempts = inserted = duplicates = history = retries = completed = 0
    identity = dict(gtin='4006381333931',brand='Example',model='X1',variant='Blue',pack_count=2,condition='NEW',title='Example X1 Blue')
    with closing(sqlite3.connect(':memory:')) as conn:
        store = FixtureStore(conn)
        for index, market in enumerate(('UK','IE'), 1):
            currency = MARKETS[market][1]
            # Construct the contract but never transmit it.
            search_request(market=market, gtin=identity['gtin'], limit=3)
            success = False
            for trial in range(1, max_attempts+1):
                if attempts >= attempt_budget:
                    audit.append(dict(market=market,event='SIMULATED_BUDGET_EXHAUSTED'))
                    break
                attempts += 1
                status = 429 if simulate_retry and trial == 1 else 200
                audit.append(dict(market=market,attempt=trial,status=classify_status(status)))
                if status == 200:
                    success = True
                    break
                if trial < max_attempts and attempts < attempt_budget:
                    retries += 1
            if not success:
                continue
            payload = {'itemSummaries':[{'itemId':f'v1|{index*100+i}|0','buyingOptions':['FIXED_PRICE'],'price':{'value':'12.50','currency':currency},'shippingOptions':[{'shippingCost':{'value':'2.00','currency':currency}}]} for i in range(3)]}
            summary = summarize_fixture(payload,market,limit=3)
            if summary['valid_price_count'] != 3:
                raise RuntimeError('FIXTURE_CONTRACT_FAILURE')
            for i, row in enumerate(payload['itemSummaries']):
                offer = dict(identity,marketplace=market,price=row['price'],shipping_quote=row['shippingOptions'][0]['shippingCost'])
                if i == 1: offer.pop('gtin')
                if i == 2: offer['pack_count'] = 1
                evidence = compare_fixture(offer,dict(identity,marketplace='IE' if market=='UK' else 'UK'),gbp_to_eur='1.20')
                args = dict(fixture_id=f'fixture-{index*10+i}',observed_at='2026-01-01T00:00:00Z')
                with conn:
                    first = store.save(evidence,**args)
                    repeat = store.save(evidence,**args)
                inserted += int(first)
                duplicates += int(not repeat)
                history += len(store.history(args['fixture_id']))
                counts[evidence['match_status']] += 1
            completed += 1
    return dict(phase='3.0G',mode='SCHEDULED_SYNTHETIC_ONLY',checked_at_utc=datetime.now(timezone.utc).isoformat(),status='COMPLETE' if completed==2 else 'INCOMPLETE',markets_completed=completed,simulated_attempt_budget=attempt_budget,simulated_attempts=attempts,simulated_retries=retries,counts=counts,fixture_observations=inserted,duplicate_insertions_prevented=duplicates,history_count=history,audit=audit,verified_opportunities=0,browse_requests=0,production_database_writes=0,purchase_recommendation=False,browse_collection_authorized=False,post_activation_authorized=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate-retry',action='store_true')
    parser.add_argument('--attempt-budget',type=int,default=8)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    report=run_rehearsal(attempt_budget=args.attempt_budget,simulate_retry=args.simulate_retry)
    text=json.dumps(report,indent=2,allow_nan=False)
    if args.output: args.output.write_text(text+'\n',encoding='utf-8')
    print(text)
    return 0 if report['status']=='COMPLETE' else 1

if __name__=='__main__': raise SystemExit(main())
