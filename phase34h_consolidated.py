"""Independent synthetic profitability evidence audit; no network or database access."""
import argparse, collections, hashlib, json, pathlib, zipfile, xml.etree.ElementTree as ET
from decimal import Decimal as D
BASE = pathlib.Path(__file__).resolve().parent / 'phase34h_evidence'
COUNTS = dict(zip('ABCDEFG', (797,841,894,925,960,996,1034)))
NAMES = dict(zip('ABCDEFG', ('revenue','fulfilment','operating','metrics','stress','capital','dashboard')))
WEIGHTS = dict(contribution=20,margin=15,investment_return=15,stress=20,capital=20,turnover=10)
ZERO = {'network_requests','paid_calls','database_writes','verified_opportunities'}
FALSE = {'live_authorized','purchases_enabled','production_ready'}
KEYS = ('supplier_ref','offer_ref','target_asin','market','currency','marketplace','method')

def key(r): return tuple(r.get(k) for k in KEYS)
def index(rows):
    out = {key(r):r for r in rows}
    if len(out)!=len(rows): raise ValueError('duplicate assessment identity')
    return out

def close(a,b,tolerance='0.02'): return abs(D(str(a))-D(str(b))) <= D(tolerance)
def present(r,*ks): return all(r.get(k) is not None for k in ks)
def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)

def load(base=BASE):
    reports, ids, hashes = {}, {}, {}
    for p,n in NAMES.items():
        path=pathlib.Path(base)/f'phase34{p.lower()}-{n}-evidence.zip'
        hashes[p]=hashlib.sha256(path.read_bytes()).hexdigest()
        with zipfile.ZipFile(path) as z:
            stem=f'phase34{p.lower()}'
            reports[p]=json.loads(z.read(stem+'_report.json'))
            root=ET.fromstring(z.read(stem+'-tests.xml'))
        cases=list(root.iter('testcase'))
        identities={(c.get('classname'),c.get('name')) for c in cases}
        if len(cases)!=COUNTS[p] or len(identities)!=len(cases) or any(c.find(t) is not None for c in cases for t in ('failure','error','skipped')): raise ValueError(f'{p}: regression evidence failed')
        if ids and not ids[next(reversed(ids))] <= identities: raise ValueError(f'{p}: earlier tests disappeared')
        ids[p]=identities
    return reports, hashes

def audit(reports):
    counts=collections.Counter(); failures=[]
    def check(group,condition,where):
        counts[group]+=1
        if not condition: failures.append(f'{group}: {where}')
    def eq(group,r,a,b,where):
        if present(r,a,b): check(group,close(r[a],r[b]),where)
    for phase,report in reports.items():
        check('phase_scope',report['phase']=='3.4'+phase and report['mode']=='SYNTHETIC_OFFLINE_ONLY',phase)
        for obj in walk(report):
            for k,v in obj.items():
                if k in ZERO: check('offline_flags',type(v) is int and v==0,phase+':'+k)
                elif k in FALSE or k.endswith(('_verified','_calibrated')): check('offline_flags',v is False,phase+':'+k)
        for name,case in report.get('cases',{}).items():
            rows=case.get('rows',case.get('summary',[])); index(rows)
            check('scenario_counts',dict(collections.Counter(r['decision'] for r in rows))==case.get('counts',case.get('summary_counts')),phase+':'+name)
            for r in rows:
                w=f'{phase}/{name}/{key(r)}'
                check('market_currency', (r['market'],r['currency']) in {('IE','EUR'),('UK','GBP')},w)
                def calc(field,inputs,fn,group):
                    if present(r,field,*inputs): check(group,close(r[field],fn(*[D(str(r[i])) for i in inputs])),w+':'+field)
                if phase=='A':
                    calc('net_revenue',['gross_revenue','output_vat'],lambda a,b:a-b,'revenue')
                    # eBay evidence includes a separate fixed fee not separately exposed.
                    if r['marketplace']=='AMAZON': calc('fee_cash',['referral_fee','fee_vat'],lambda a,b:a+b,'revenue')
                    calc('fee_net',['fee_cash','fee_vat_recoverable'],lambda a,b:a-b,'revenue')
                    calc('partial_contribution',['net_revenue','fee_net','net_landed_per_pack'],lambda a,b,c:a-b-c,'revenue')
                if phase=='B':
                    calc('remaining_contribution',['partial_contribution','fulfilment_net_per_pack'],lambda a,b:a-b,'fulfilment')
                    calc('combined_upfront_eur',['cash_required_eur','incremental_upfront_eur'],lambda a,b:a+b,'fulfilment')
                if phase=='C':
                    calc('total_operating_net',['advertising_net','storage_net','expected_return_loss','nonreturn_inventory_loss_net','other_operating_net'],lambda *a:sum(a),'operating')
                    calc('contribution_after_operating',['remaining_contribution','total_operating_net'],lambda a,b:a-b,'operating')
                if phase=='D':
                    calc('scenario_contribution',['contribution_per_order','scenario_orders'],lambda a,b:a*b,'metrics')
                    calc('scenario_earnings_before_income_tax',['scenario_contribution','allocated_overhead'],lambda a,b:a-b,'metrics')
                if phase=='F' and r.get('simulation'):
                    s=r['simulation']; i=r['cash_inputs']; cash=D(i['available_eur'])-D(i['upfront_eur'])-D(i['overhead_eur'])-D(i['storage_reserve_eur']); stock=i['inventory_packs']; low=cash; receipts=D(0); orders=0
                    for day,l in enumerate(s['ledger'],1):
                        cash-=D(l['dispatch_cash']); low=min(low,cash); cash+=D(l['settled_cash']); stock-=l['orders']; orders+=l['orders']; receipts+=D(i['settlement_per_order_eur'])*l['orders']-D(l['settled_cash'])
                        check('capital_daily_cash',close(cash,l['closing_cash']),w+f' day {day}')
                        check('capital_daily_stock',stock==l['stock'] and stock>=0 and day==l['day'],w+f' day {day}')
                    for field,value in [('closing_cash_eur',cash),('peak_cash_committed_eur',D(i['available_eur'])-low),('peak_funding_gap_eur',max(D(0),-low)),('unsettled_receipts_eur',receipts),('remaining_inventory',stock),('sold_orders',orders)]: check('capital_totals',close(s[field],value),w+':'+field)
    for name in ('irish_amazon','uk_fba','irish_ebay'):
        a=reports['A']['cases'][name]['rows']; ia={key(r)[:-1]:r for r in a}
        prev=None
        for p,fields in [('B',('net_revenue','fee_net','net_landed_per_pack','partial_contribution')),('C',('net_revenue','remaining_contribution','combined_upfront_eur')),('D',('net_revenue','combined_upfront_eur'))]:
            rows=reports[p]['cases'][name]['rows']; ix=index(rows)
            for k,r in ix.items():
                old=ia[k[:-1]] if p=='B' else prev[k]
                for f in fields: check('cross_module_values',r.get(f)==old.get(f),f'{p}/{name}/{k}/{f}')
                check('cross_module_decisions',r['upstream_decision']==old['decision'],f'{p}/{name}/{k}')
            prev=ix
        e=reports['E']['cases'][name]; f=index(reports['F']['cases'][name]['rows']); es=index(e['summary'])
        for k,r in es.items():
            check('stress_capital_decision',f[k]['stress_decision']==r['decision'],f'{name}/{k}')
            for scenario,block in e['scenarios'].items():
                sr=index(block['rows'])[k]
                check('stress_baseline_decision',sr['baseline_decision']==prev[k]['decision'],f'{name}/{scenario}/{k}')
                if present(sr,'stressed_contribution','stressed_orders','allocated_overhead','stressed_earnings'): check('stress_earnings',close(sr['stressed_earnings'],D(sr['stressed_contribution'])*sr['stressed_orders']-D(sr['allocated_overhead'])),f'{name}/{scenario}/{k}')
    g=reports['G']; rows=g['rows']; check('scoring_weights',g['weights']==WEIGHTS,'G'); check('dashboard_counts',g['assessed']==len(rows) and g['counts']==dict(collections.Counter(r['decision'] for r in rows)),'G')
    expected={(name,key(r)):r for name,c in reports['F']['cases'].items() for r in c['rows']}
    actual={(r['scenario'],key(r)):r for r in rows}; check('dashboard_identity',len(actual)==len(rows) and actual.keys()==expected.keys(),'G')
    for k,r in actual.items():
        f=expected[k]; c=r['components']; check('score_components',set(c)==set(WEIGHTS) and all(v is None or type(v) is int and 0<=v<=WEIGHTS[n] for n,v in c.items()),str(k))
        coverage=sum(WEIGHTS[n] for n,v in c.items() if v is not None); check('score_coverage',r['component_coverage_points']==coverage,str(k))
        check('score_arithmetic',r['score']==(sum(v for v in c.values() if v is not None) if coverage else None),str(k))
        check('capital_decision_propagation',r['capital_decision']==f['decision'],str(k)); check('stress_decision_propagation',r['stress_decision']==f['stress_decision'],str(k))
        if 'Rejected' in (r['capital_decision'],r['stress_decision'],r['metrics_decision']): check('rejection_priority',r['decision']=='Rejected',str(k))
        if r['decision']=='Candidate': check('candidate_gate',coverage==100 and r['score']>=70 and not any(x in ('Review','Rejected') for x in (r['capital_decision'],r['stress_decision'],r['metrics_decision'])),str(k))
        if f.get('simulation'):
            for a,b in [('peak_cash_eur','peak_cash_committed_eur'),('funding_gap_eur','peak_funding_gap_eur'),('sell_through_percent','sell_through_percent')]: check('dashboard_capital_values',r[a]==f['simulation'][b],str(k)+a)
    return {'status':'PASS' if not failures else 'FAIL','checks':dict(counts),'checks_total':sum(counts.values()),'failures':failures,'assessments':len(rows),'counts':g['counts']}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--fresh-dir'); p.add_argument('--output',default='phase34h_report.json'); args=p.parse_args(); reports,hashes=load(); archived=audit(reports)
    result=archived.copy()
    if args.fresh_dir:
        fresh={k:json.loads((pathlib.Path(args.fresh_dir)/f'phase34{k.lower()}_report.json').read_text()) for k in NAMES}
        result=audit(fresh)
        result['archived_audit']=archived
        result['fresh_reports_match_archived']={k:fresh[k]==reports[k] for k in NAMES}
    result.update(phase='3.4H',mode='OFFLINE_EVIDENCE_AUDIT',archive_sha256=hashes,production_ready=False,live_authorized=False,purchases_enabled=False,verified_opportunities=0)
    pathlib.Path(args.output).write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result,indent=2)); return int(result['status']!='PASS')
if __name__=='__main__': raise SystemExit(main())
