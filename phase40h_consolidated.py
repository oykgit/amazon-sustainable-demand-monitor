"""Independent audit of fixed offline Phase 4.0 evidence; never a production release gate."""
import argparse
from collections import Counter
from decimal import Decimal as D, ROUND_HALF_UP, ROUND_FLOOR
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile

NAMES={'A':'phase40a-orchestration','B':'phase40b-discovery','C':'phase40c-reselling','D':'phase40d-launch','E':'phase40e-enrichment','F':'phase40f-scheduler','PG':'phase40f-postgres','G':'phase40g-dashboard'}
TOTALS=dict(zip(NAMES,(1087,1126,1166,1207,1243,1284,1301,1346)))
ARCHIVE_SHA256={'A': '3c9e0e77279ba5e9e528ffa4ca26ced438654fad5e55f55c085d3d7fd0736056', 'B': '66f2e491e304f95a05eef01312176eda8f5e49b32654ca9409cd96e435d5a939', 'C': 'bea0758d7ea11c3baf471d0d5be0139246dae550566e120728b375ec322af47b', 'D': '4b43168684af4931d52e9b4141622eb2dcb7e5fd3630fa18ef3ddf05b2953895', 'E': '0f2682ef1a041d5564f1288eb63e2687d02a577414a6d5e8365cd824a2742ea9', 'F': '9b1e5fc13d0b97397ea542ea9abc6aa762913b468cd9a2b61b9f04165810f74d', 'PG': '68cd1ea35f415e9fb1ce9a577ca9b2fe3185db48145fbf6902f33240c9bd22a1', 'G': 'ba216ec79420e793974e745b67caeaed18ec61c72a15e5e25969469e265a1f61'}
SAFETY={'network_requests':0,'paid_calls':0,'database_writes':0,'verified_opportunities':0,'live_authorized':False,'purchases_enabled':False,'production_ready':False}
GATES=['Phase 4.0E full financial pipeline and FBA/FBM comparison','Product-specific competition and evidence provenance validation','Secure Neon migration, permissions and cross-run persistence','Authorized provider refresh and provider-specific quota management','Live marketplace authorization and production validation']
ROOT=Path(__file__).resolve().parent/'phase40h_evidence'
MONEY=lambda x:D(x).quantize(D('.01'),rounding=ROUND_HALF_UP)
FIELDS=('price_drop','acquisition_rise','advertising_rise','fulfilment_rise','return_points','extra_months','fx_rise','volume_drop')
MOD=dict(zip(FIELDS,(10,10,25,10,2,1,5,20)))
SEV=dict(zip(FIELDS,(20,20,50,20,5,3,10,40)))

class Checks:
    def __init__(self):self.counts=Counter();self.failures=[]
    def check(self,group,ok,label):
        self.counts[group]+=1
        if not ok:self.failures.append(f'{group}: {label}')
    def eq(self,group,a,b,label):self.check(group,a==b,label)

def archive_reports(root=ROOT):
    reports={}; hashes={}; c=Checks(); prev=set()
    for key,name in NAMES.items():
        p=Path(root)/(name+'-evidence.zip'); hashes[key]=sha256(p.read_bytes()).hexdigest()
        c.eq('archive_digest',hashes[key],ARCHIVE_SHA256[key],key+' original archive digest')
        with ZipFile(p) as z:
            if z.testzip() is not None:raise ValueError('CORRUPT_ARCHIVE')
            js=[n for n in z.namelist() if n.endswith('.json')]; xml=[n for n in z.namelist() if n.endswith('.xml')]
            if len(js)!=1 or len(xml)!=1 or len(z.namelist())!=2:raise ValueError('INVALID_ARCHIVE_CONTENTS')
            reports[key]=json.loads(z.read(js[0])); cases=ET.fromstring(z.read(xml[0])).findall('.//testcase')
        ids={(x.get('classname'),x.get('name')) for x in cases}
        c.eq('archived_tests',len(cases),TOTALS[key],key+' count');c.eq('archived_tests',len(ids),len(cases),key+' unique')
        c.check('archived_tests',all(x.get('classname') and x.get('name') and not any(x.find(k) is not None for k in ('failure','error','skipped')) for x in cases),key+' success')
        c.check('archived_tests',prev<=ids,key+' cumulative identity coverage');prev=ids
    return reports,hashes,c

def audit(r,c=None):
    c=c or Checks(); eq=c.eq; ck=c.check
    def safety(x,path):
        if isinstance(x,dict):
            for k,v in x.items():
                if k in SAFETY:ck('safety',type(v) is type(SAFETY[k]) and v==SAFETY[k],path+'/'+k)
                if k in ('neon_writes','provider_refresh_executed'):ck('safety',type(v) is (int if k=='neon_writes' else bool) and v==0,path+'/'+k)
                safety(v,path+'/'+k)
        elif isinstance(x,list):
            for i,v in enumerate(x):safety(v,path+'/'+str(i))
    for k in NAMES:
        x=r[k];eq('scope',x['phase'],'4.0'+('F' if k=='PG' else k),k)
        ck('scope',all(s in x for s in SAFETY),k+' safety fields');safety(x,k)
        eq('scope',x['mode'],{'F':'SYNTHETIC_DISPOSABLE_SQLITE','PG':'DISPOSABLE_POSTGRES_ONLY'}.get(k,'SYNTHETIC_OFFLINE_ONLY'),k+' mode')
    a,b,rs,la,e,f,pg,g=(r[k] for k in NAMES)
    for k,x,n,blocked in [('A',a,4,16),('B',b,4,16),('C',rs,2,8),('D',la,2,8)]:
        eq('routing',len(x['lanes']),n,k);eq('routing',len(x['blocked_provider_routes']),blocked,k)
        for lane in x['blocked_provider_routes']:
            scope=lane.get('scope',lane);ck('routing',scope['provider']!='synthetic' and scope['status']=='PROVIDER_BLOCKED',k+' blocked provider')
    for k,x in [('A',a),('B',b),('C',rs),('D',la)]:
        expected_scopes={(m,en) for m in ('IE','UK') for en in (('RESELLING','FBA_LAUNCH') if k in ('A','B') else ('RESELLING',) if k=='C' else ('FBA_LAUNCH',))}
        eq('routing',{(l['scope']['market'],l['scope']['engine']) for l in x['lanes']},expected_scopes,k+' scope coverage')
        eq('routing',{(l.get('scope',l)['market'],l.get('scope',l)['engine'],l.get('scope',l)['provider']) for l in x['blocked_provider_routes']},{(m,en,p) for m,en in expected_scopes for p in ('authorized_feed','keepa','amazon_official','dataforseo')},k+' blocked coverage')
        for l in x['lanes']:
            scope=l['scope'];eq('routing',scope['provider'],'synthetic',k);eq('routing',scope['currency'],'EUR' if scope['market']=='IE' else 'GBP',k);eq('routing',D(scope['available_eur']),D(600),k)
        field={'A':'rows','B':'products','C':'assessments','D':'assessments'}[k];items=[y for l in x['lanes'] for y in l[field]]
        eq('routing',dict(Counter(y['decision' if k=='A' else 'status'] for y in items)),x['counts'],k+' counts')
        if k=='A':
            eq('routing',len(items),x['assessed'],k+' count')
            for y in items:ck('decisions',y['decision'] in ('Review','Rejected') and 'HISTORICAL_PRICE_NOT_LINKED_TO_FINANCIAL_SCENARIO' in y['reasons'] and (y['finance_decision']!='Rejected' or y['decision']=='Rejected'),'A restriction')
    products={}; niches={} 
    for l in b['lanes']:
        m,en=l['scope']['market'],l['scope']['engine']
        for p in l['products']:
            if p['status']=='ENRICHMENT_QUEUE':products[m,en,p['asin']]=p
        for n in l['niches']:niches[m,n['category'],n['keyword']]=n
    eq('discovery',sum(len(l['queries']) for l in b['lanes']),b['query_routes'],'keywords');eq('discovery',sum(len(l['products']) for l in b['lanes']),b['product_assessments'],'products');eq('discovery',len(niches),b['niche_routes'],'niches')
    expected={}
    for l in rs['lanes']:
        for x in l['assessments']:
            m=l['market'];ck('discovery',(m,'RESELLING',x['asin']) in products,'resale target')
            if x['status']=='ENRICHMENT_QUEUE':
                key=(m,'RESELLING',x['asin'],x['source_ref']);ck('identity',key not in expected,str(key));expected[key]=x
                eq('sourcing',D(x['minimum_delivered_price'])-D(x['acquisition_per_pack']),D(x['pre_fee_spread']),str(key))
                eq('sourcing',D(x['illustrative_commitment_eur']),MONEY(D(x['minimum_commitment'])*(D('1.2') if m=='UK' else 1)),str(key)+' fx')
    for l in la['lanes']:
        for x in l['assessments']:
            m=l['market'];n=niches[m,x['category'],x['keyword']];eq('discovery',x['reference_asins'],n['reference_asins'],x['keyword'])
            if x['status']=='ENRICHMENT_QUEUE':
                for q in x['quotes']:
                    if q['status']=='ENRICHMENT_QUEUE':
                        key=(m,'FBA_LAUNCH',x['design_id'],q['supplier_ref']);ck('identity',key not in expected,str(key));expected[key]=(x,q)
    rows={}
    for x in e['assessments']:
        m,en=x['market'],x['engine']; subject=x.get('asin',x.get('design_id'));key=(m,en,subject,x['source_ref']); label=str(key)
        ck('identity',key not in rows,label);rows[key]=x;src=expected[key]
        eq('identity',x['currency'],'EUR' if m=='IE' else 'GBP',label);eq('identity',x['prior_status'],'ENRICHMENT_QUEUE',label)
        eq('history',sorted(h['asin'] for h in x['history']),sorted(x['reference_asins']),label)
        for h in x['history']:ck('history',h['market']==m and h['engine']==en and h['months']==24 and h['screening_candidate'] is True,label)
        price=min(D(x['current_price']),*(D(h['conservative_price']) for h in x['history'])).quantize(D('.01'),rounding=ROUND_FLOOR)
        eq('history',D(x['linked_price']),price,label)
        base=x['financial']['baseline'];land=D(base['landed']);qty=base['orders'];overhead=D(base['fixed_overhead_including_setup'])
        if en=='RESELLING':
            eq('sourcing',x['reference_asins'],[subject],label);eq('sourcing',D(x['current_price']),D(src['minimum_delivered_price']),label);eq('sourcing',land,D(src['acquisition_per_pack']),label);eq('sourcing',land*qty,D(src['minimum_commitment']),label)
        else:
            design,q=src;eq('sourcing',x['reference_asins'],design['reference_asins'],label);eq('sourcing',qty,q['moq'],label);eq('sourcing',land,MONEY((D(q['cash_commitment'])-overhead+100)/qty),label);ck('history','REFERENCE_HISTORY_NOT_NEW_DESIGN_DEMAND' in x['reasons'],label)
        exact_land=land if en=='RESELLING' else (D(q['cash_commitment'])-overhead+100)/qty
        shocks={'baseline':dict.fromkeys(FIELDS,0),'moderate':MOD,'severe':SEV,**{k:dict(dict.fromkeys(FIELDS,0),**{k:MOD[k]}) for k in FIELDS}}
        eq('financial',set(x['financial']),set(shocks),label)
        for name,s in shocks.items():
            y=x['financial'][name]; tag=label+'/'+name;vat=D(23 if m=='IE' else 20)
            p=MONEY(price*(1-D(s['price_drop'])/100));cost=D(y['landed']);net=p-MONEY(p*vat/(100+vat));fee=max(MONEY(p*D('.15')),D('.30'));fee+=MONEY(fee*vat/100);ful=MONEY(D('3.50')*(1+D(s['fulfilment_rise'])/100)*(1+vat/100));before=net-fee-cost-ful
            ads=MONEY(p*D('.15')*(1+D(s['advertising_rise'])/100)*D('.4'));storage=MONEY(D('.15')*(2+s['extra_months']));returns=MONEY((net+D('1.50'))*D(5+s['return_points'])/100);unit=before-ads-storage-returns-D('.50');orders=int(D(qty)*(1-D(s['volume_drop'])/100))
            for field,value in [('price',p),('net_revenue',net),('fee_cash',fee),('fulfilment',ful),('before_operating',before),('unit_contribution',unit),('earnings',unit*orders-overhead),('margin_percent',MONEY(unit/net*100)),('funding_gap_eur',max(D(0),D(y['peak_cash_eur'])-600))]:eq('financial',D(y[field]),value,tag+'/'+field)
            eq('financial',y['orders'],orders,tag+' orders');eq('financial',D(y['fixed_overhead_including_setup']),overhead,tag+' overhead')
            eq('financial',cost,MONEY(exact_land*(1+D(s['acquisition_rise'])/100)),tag+' acquisition')
        ck('decisions',x['status']=='REJECTED' and (D(base['unit_contribution'])<2 or D(base['earnings'])<=0 or any(D(y['funding_gap_eur'])>0 for y in x['financial'].values())),label)
    eq('identity',set(rows),set(expected),'enrichment coverage');eq('decisions',e['counts'],dict(Counter(x['status'] for x in rows.values())),'enrichment counts')
    for key in ('F','PG'):
        q=r[key];ids=set()
        for t in q['queue']:
            k=(t['market'],t['engine'],t['subject'],t['source']);ident=sha256(json.dumps(list(k),separators=(',',':')).encode()).hexdigest();eq('queue',t['id'],ident,str(k));ck('queue',k not in ids,str(k));ids.add(k);eq('queue',t['last_result'],rows[k]['status'],str(k));ck('queue',t['state']=='WAITING' and t['attempts']==0,str(k))
        eq('queue',ids,set(rows),key+' coverage');eq('queue',q['repeat'],{'inserted':0,'duplicates':len(rows)},key+' dedup');eq('queue',q['initial'],{'inserted':len(rows),'duplicates':0},key+' insert');eq('queue',q['early_claims']+q['same_day_extra_claims'],0,key+' denied');eq('queue',sum(u['units'] for u in q['simulated_usage']),q['first_due_claims']+q['next_day_claims'],key+' usage');ck('queue',all(0<=u['units']<=5 for u in q['simulated_usage']),key+' cap')
    for field in ('queue','events','simulated_usage','initial','repeat'):eq('parity',f[field],pg[field],field)
    dashboard={}
    for t in g['rows']:
        k=(t['market'],t['engine'],t['subject'],t['source']);ck('dashboard',k not in dashboard,str(k));dashboard[k]=t;x=rows[k];q=next(y for y in pg['queue'] if y['id']==t['id']);base=x['financial']['baseline'];severe=x['financial']['severe']
        for field,value in [('decision',x['status']),('linked_price',x['linked_price']),('current_price',x['current_price']),('baseline_contribution',base['unit_contribution']),('severe_contribution',severe['unit_contribution']),('baseline_peak_eur',base['peak_cash_eur']),('baseline_gap_eur',base['funding_gap_eur']),('severe_gap_eur',severe['funding_gap_eur']),('reasons',x['reasons']),('currency',x['currency']),('method',x['method']),('due',q['due']),('state',q['state']),('priority',q['priority']),('attempts',q['attempts'])]:eq('dashboard',t[field],value,str(k)+'/'+field)
    eq('dashboard',g['queue_mode'],'DISPOSABLE_POSTGRES_ONLY','queue mode');eq('dashboard',g['queue_counts'],dict(Counter(x['state'] for x in pg['queue'])),'queue counts');eq('dashboard',g['duplicates_prevented'],pg['repeat']['duplicates'],'dedup');eq('dashboard',g['daily_rehearsal_cap'],5,'cap');eq('dashboard',g['discovery'],dict(keyword_routes=b['query_routes'],product_assessments=b['product_assessments'],niche_routes=b['niche_routes'],reselling_counts=rs['counts'],launch_counts=la['counts']),'discovery counts');eq('dashboard',set(dashboard),set(rows),'coverage');eq('dashboard',g['usage'],pg['simulated_usage'],'usage');eq('dashboard',g['events'],pg['events'],'events');eq('dashboard',g['counts'],dict(Counter(x['status'] for x in rows.values())),'counts');eq('gates',g['outstanding_gates'],GATES,'mandatory gates');ck('gates',g['phase40e_completion_required'] is True,'4.0E incomplete')
    return dict(status='FAIL' if c.failures else 'PASS_OFFLINE_AUDIT',checks=dict(c.counts),checks_total=sum(c.counts.values()),failures=c.failures,assessments=len(rows),outstanding_gates=GATES,phase40_complete=False,**SAFETY)

def run(root=ROOT,fresh_dir=None):
    r,hashes,c=archive_reports(root); archived=audit(r,c);out=dict(phase='4.0H',archived=archived,archive_sha256=hashes,**SAFETY)
    if fresh_dir:
        fresh={k:json.loads((Path(fresh_dir)/(k+'.json')).read_text()) for k in NAMES};fc=Checks();result=audit(fresh,fc);matches={k:fresh[k]==r[k] for k in NAMES};out.update(fresh=result,fresh_matches_archive=matches,status='PASS_OFFLINE_AUDIT' if archived['status']==result['status']=='PASS_OFFLINE_AUDIT' and all(matches.values()) else 'FAIL')
    else:out['status']='ARCHIVED_ONLY' if archived['status']=='PASS_OFFLINE_AUDIT' else 'FAIL'
    out.update(phase40_complete=False,outstanding_gates=GATES);return out

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--fresh-dir');args=p.parse_args();result=run(fresh_dir=args.fresh_dir);print(json.dumps(result,indent=2));raise SystemExit(result['status']=='FAIL')
