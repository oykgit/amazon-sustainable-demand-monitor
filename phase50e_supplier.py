"""Synthetic sourcing evidence assessment; no supplier contact or legal certification."""
import argparse, datetime as dt, hashlib, json
from pathlib import Path
from phase50d_finance import build as finance_build, assess as finance_assess, dec
GATES=('identity','quotation','sample_inspection','product_safety','labelling','ip_clearance','listing_eligibility','regulatory_scope','payment_terms')
STRATEGIES=('GENERIC','PRIVATE_LABEL','BRANDED_RESALE')

def assess_quote(q, baseline, as_of):
    if q.get('evidence_kind')!='SIMULATED' or q.get('currency')!='GBP': raise ValueError('Only simulated GBP evidence')
    if q.get('strategy') not in STRATEGIES: raise ValueError('Invalid strategy')
    for key in ('quote_id','supplier_id','source_ref'):
        if not isinstance(q.get(key),str) or not q[key].strip(): raise ValueError('Missing provenance or identity')
    result=dict(quote_id=q['quote_id'],supplier_id=q['supplier_id'],strategy=q['strategy'],source_ref=q['source_ref'],evidence_kind='SIMULATED',missing=[],reasons=[],financial=None,verified_supplier=False)
    gates=q.get('gates',{})
    required=GATES+({'GENERIC':('unbranded_supply',),'PRIVATE_LABEL':('manufacturing_capability','own_brand_packaging','differentiation'),'BRANDED_RESALE':('authenticity','resale_permission')}[q['strategy']])
    if not isinstance(gates,dict) or any(v is not None and type(v) is not bool for v in gates.values()): raise ValueError('Invalid gate values')
    result['missing']=[k for k in required if gates.get(k) is None]
    result['reasons']=[k for k in required if gates.get(k) is False]
    for k in ('quote_date','valid_until','moq','lead_days','financial_quote'):
        if q.get(k) is None: result['missing'].append(k)
    if q.get('quote_date') is not None and q.get('valid_until') is not None:
        issued=dt.date.fromisoformat(q['quote_date']); expiry=dt.date.fromisoformat(q['valid_until']); now=dt.date.fromisoformat(as_of)
        if issued>now or expiry<issued: raise ValueError('Invalid quote dates')
        if expiry<now or (now-issued).days>7: result['missing'].append('fresh quotation')
    for k in ('moq','lead_days'):
        if q.get(k) is not None and (type(q[k]) is not int or not 1<=q[k]<=100000): raise ValueError('Invalid quantity or lead time')
    fq=q.get('financial_quote')
    if fq is not None:
        if not isinstance(fq,dict) or fq.get('quote_date')!=q.get('quote_date'): raise ValueError('Financial quote date mismatch')
        if q.get('moq') is not None and type(fq.get('quantity')) is int and fq['quantity']<q['moq']: result['reasons'].append('quantity below MOQ')
        # Reuse full financial calculation rather than inheriting an unrelated supplier cost.
        r=finance_assess(dict(asin=baseline['asin'],title=baseline['title'],status='SIMULATED_HISTORY_SCREEN_PASSED'),fq,as_of)
        result['financial']=r
        if r['status']=='PENDING_EVIDENCE': result['missing']+=['finance:'+x for x in r['missing']]
        if r['status']=='SIMULATED_FINANCIAL_REJECTED': result['reasons']+=['finance:'+x for x in r['reasons']]
    result['status']='REJECTED' if result['reasons'] else 'PENDING_EVIDENCE' if result['missing'] else 'SIMULATED_QUOTE_ELIGIBLE'
    result['lead_days']=q.get('lead_days'); result['moq']=q.get('moq'); result['valid_until']=q.get('valid_until')
    return result

def build(feed,history,finance,sourcing):
    f=finance_build(feed,history,finance)
    if sourcing.get('schema')!='phase50e-sourcing-v1' or sourcing.get('mode')!='SYNTHETIC_OFFLINE_ONLY' or sourcing.get('marketplace')!='Amazon UK' or sourcing.get('as_of')!=f['as_of']: raise ValueError('Invalid sourcing contract')
    quotes=sourcing['products']; ids={p['asin'] for p in f['products']}
    if not isinstance(quotes,dict) or not set(quotes)<=ids: raise ValueError('Unknown product identity')
    rows=[]; seen=set()
    for p in f['products']:
        out=dict(asin=p['asin'],title=p['title'],finance_status=p['status'],quotes=[],preferences={},verified_opportunity=False,evidence_kind='SIMULATED')
        if p['status']!='SIMULATED_FINANCIAL_SCREEN_PASSED': out['status']='WITHHELD_FINANCE'; rows.append(out); continue
        qs=quotes.get(p['asin'],[])
        if not isinstance(qs,list) or len(qs)>100: raise ValueError('Invalid quotes')
        for q in qs:
            if not isinstance(q,dict): raise ValueError('Invalid quote')
            r=assess_quote(q,p,f["as_of"])
            if r['quote_id'] in seen: raise ValueError('Duplicate quote identity')
            seen.add(r['quote_id']); out['quotes'].append(r)
        for b in ('500','1000'):
            eligible=[r for r in out['quotes'] if r['status']=='SIMULATED_QUOTE_ELIGIBLE' and r['financial']['metrics']['affordable'][b]]
            eligible.sort(key=lambda r:(dec(r['financial']['metrics']['roi']),dec(r['financial']['metrics']['unit_profit_eur'])),reverse=True)
            if not eligible: out['preferences'][b]=None
            elif len(eligible)>1 and all(eligible[0]['financial']['metrics'][k]==eligible[1]['financial']['metrics'][k] for k in ('roi','unit_profit_eur')): out['preferences'][b]=None
            else: out['preferences'][b]=eligible[0]['quote_id']
        out['status']='SIMULATED_PROVISIONAL_SOURCING_PREFERENCE' if any(out['preferences'].values()) else 'PENDING_OR_REJECTED_SOURCING'
        out['comparison_complete']=False # finite fictional quotes cannot establish market coverage
        out['next_actions']=['Obtain authorized supplier evidence','Verify product-specific regulatory scope and documents','Inspect physical samples','Revalidate landed costs and tax treatment','Obtain final human purchase approval']
        rows.append(out)
    return dict(phase='5.0E',status='OFFLINE_SOURCING_READY',mode='SYNTHETIC_OFFLINE_ONLY',marketplace='Amazon UK',as_of=f['as_of'],products=rows,counts={s:sum(p['status']==s for p in rows) for s in ('WITHHELD_FINANCE','PENDING_OR_REJECTED_SOURCING','SIMULATED_PROVISIONAL_SOURCING_PREFERENCE')},network_requests=0,paid_calls=0,database_writes=0,emails_sent=0,orders_placed=0,verified_live_opportunities=0,live_authorized=False,purchases_enabled=False,commercial_reporting_enabled=False,production_ready=False,remaining_gates=['AUTHORIZED_SUPPLIER_DISCOVERY','INDEPENDENT_IDENTITY_AND_QUOTE_VERIFICATION','PRODUCT_SPECIFIC_REGULATORY_AND_IP_REVIEW','PHYSICAL_SAMPLE_INSPECTION','LIVE_FINANCIAL_EVIDENCE','DURABLE_STORAGE','SCHEDULER_COMMISSIONING'])

def main():
    p=argparse.ArgumentParser()
    for k,default in [('feed','fixtures/phase50b/feed.json'),('history','fixtures/phase50c/history.json'),('finance','fixtures/phase50d/finance.json'),('sourcing','fixtures/phase50e/sourcing.json')]: p.add_argument('--'+k,type=Path,default=Path(default))
    p.add_argument('--output',type=Path,required=True); a=p.parse_args()
    r=build(a.feed,*[json.loads(getattr(a,k).read_bytes()) for k in ('history','finance','sourcing')]); r['input_sha256']={k:hashlib.sha256(getattr(a,k).read_bytes()).hexdigest() for k in ('feed','history','finance','sourcing')}; a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(r,indent=2)+'\n'); print(r['status'])
if __name__=='__main__': main()
