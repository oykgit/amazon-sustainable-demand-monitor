"""Read-only discovery dashboard and isolated scheduled rehearsal; never a live queue."""
import argparse
import json
from collections import Counter
from decimal import Decimal, InvalidOperation
from datetime import datetime
from phase40a_orchestration import SAFETY, MARKETS, ENGINES
from phase40b_discovery import report as discovery_report
from phase40c_reselling import report as resale_report
from phase40d_launch import report as launch_report
from phase40e_enrichment import report as enrichment_report
from phase40f_scheduler import identity, demonstration, stamp, RANK

GATES = ('Phase 4.0E full financial pipeline and FBA/FBM comparison',
         'Product-specific competition and evidence provenance validation',
         'Secure Neon migration, permissions and cross-run persistence',
         'Authorized provider refresh and provider-specific quota management',
         'Live marketplace authorization and production validation')
MODES = ('SYNTHETIC_DISPOSABLE_SQLITE', 'DISPOSABLE_POSTGRES_ONLY')
STATUSES = ('REJECTED', 'REVIEW_REQUIRED')
STATES = ('WAITING', 'LEASED', 'PAUSED')

def check_safety(obj):
    if isinstance(obj, dict):
        for k,v in obj.items():
            if k in SAFETY and (type(v) is not type(SAFETY[k]) or v != SAFETY[k]):
                raise ValueError('UNSAFE_REPORT')
            check_safety(v)
    elif isinstance(obj, list):
        for x in obj: check_safety(x)

def require_safe(obj):
    if any(k not in obj for k in SAFETY): raise ValueError('SAFETY_FIELDS_MISSING')
    check_safety(obj)

def amount(x):
    if x is None: return None
    if isinstance(x,bool): raise ValueError('INVALID_AMOUNT')
    try: v=Decimal(str(x))
    except (InvalidOperation,ValueError): raise ValueError('INVALID_AMOUNT') from None
    if not v.is_finite(): raise ValueError('INVALID_AMOUNT')
    return str(v)

def combine(e,q):
    require_safe(e); require_safe(q)
    if e.get('phase')!='4.0E' or e.get('mode')!='SYNTHETIC_OFFLINE_ONLY' or q.get('phase')!='4.0F' or q.get('mode') not in MODES:
        raise ValueError('INVALID_REPORT_SCOPE')
    if q.get('phase40e_completion_required') is not True or q.get('provider_refresh_executed') is not False or type(q.get('neon_writes')) is not int or q['neon_writes']!=0:
        raise ValueError('INVALID_QUEUE_SAFETY')
    rows={}; queue={}
    for a in e['assessments']:
        require_safe(a); key,m,engine,subject,source=identity(a)
        if key in rows or a['currency']!=MARKETS[m] or a['status'] not in STATUSES or a['method']!='FBA': raise ValueError('INVALID_ASSESSMENT')
        rows[key]=a
    if dict(Counter(a['status'] for a in rows.values()))!=e['counts']: raise ValueError('ASSESSMENT_COUNT_MISMATCH')
    for t in q['queue']:
        key,m,engine,subject,source=identity(dict(t,asin=t['subject'],design_id=t['subject'],source_ref=t['source']))
        if key!=t['id'] or key in queue or key not in rows: raise ValueError('QUEUE_IDENTITY_MISMATCH')
        if t['state'] not in STATES or t['priority'] not in RANK or type(t['attempts']) is not int or not 0<=t['attempts']<=3: raise ValueError('INVALID_QUEUE_STATE')
        if stamp(datetime.fromisoformat(t['due']))!=t['due']: raise ValueError('INVALID_DUE_DATE')
        if t['last_result'] not in (*STATUSES,'TEMPORARY_FAILURE','PERMANENT_CONFLICT'): raise ValueError('INVALID_QUEUE_RESULT')
        if t['last_result'] in STATUSES and t['last_result']!=rows[key]['status']: raise ValueError('QUEUE_DECISION_MISMATCH')
        queue[key]=t
    if set(rows)!=set(queue): raise ValueError('QUEUE_COVERAGE_MISMATCH')
    out=[]
    for key,a in rows.items():
        t=queue[key]; f=a['financial'] or {}; b=f.get('baseline',{}); severe=f.get('severe',{})
        if b and amount(b['price'])!=amount(a['linked_price']): raise ValueError('PRICE_LINK_MISMATCH')
        out.append(dict(id=key,market=a['market'],engine=a['engine'],subject=t['subject'],source=t['source'],currency=a['currency'],method=a['method'],decision=a['status'],reasons=a['reasons'],state=t['state'],priority=t['priority'],attempts=t['attempts'],due=t['due'],last_result=t['last_result'],current_price=amount(a.get('current_price')),linked_price=amount(a.get('linked_price')),baseline_contribution=amount(b.get('unit_contribution')),severe_contribution=amount(severe.get('unit_contribution')),baseline_peak_eur=amount(b.get('peak_cash_eur')),baseline_gap_eur=amount(b.get('funding_gap_eur')),severe_gap_eur=amount(severe.get('funding_gap_eur')),**SAFETY))
    usage=q['simulated_usage']; days=set()
    for u in usage:
        if datetime.fromisoformat(u['day']).date().isoformat()!=u['day'] or u['day'] in days or type(u['units']) is not int or not 0<=u['units']<=5: raise ValueError('INVALID_REHEARSAL_USAGE')
        days.add(u['day'])
    if sum(u['units'] for u in usage)!=q['first_due_claims']+q['next_day_claims'] or q['early_claims']!=0 or q['same_day_extra_claims']!=0: raise ValueError('CLAIM_COUNT_MISMATCH')
    if q['initial']!={'inserted':len(rows),'duplicates':0} or q['repeat']!={'inserted':0,'duplicates':len(rows)}: raise ValueError('INGEST_COUNT_MISMATCH')
    return dict(phase='4.0G',mode='SYNTHETIC_OFFLINE_ONLY',queue_mode=q['mode'],rows=sorted(out,key=lambda x:(x['due'],RANK[x['priority']],x['id'])),counts=dict(Counter(x['decision'] for x in out)),queue_counts=dict(Counter(x['state'] for x in out)),usage=usage,daily_rehearsal_cap=5,events=q['events'],duplicates_prevented=q['repeat']['duplicates'],outstanding_gates=list(GATES),phase40e_completion_required=True,neon_writes=0,provider_refresh_executed=False,**SAFETY)

def report(*,postgres=False):
    if postgres:
        from phase40f_postgres import demonstration as pg_demo
        q=pg_demo()
    else: q=demonstration()
    result=combine(enrichment_report(),q)
    d,r,f=discovery_report(),resale_report(),launch_report()
    for v in (d,r,f): require_safe(v)
    result['discovery']=dict(keyword_routes=d['query_routes'],product_assessments=d['product_assessments'],niche_routes=d['niche_routes'],reselling_counts=r['counts'],launch_counts=f['counts'])
    return result

def filtered(r,*,market='All',engine='All',decision='All',state='All'):
    for value,allowed in ((market,MARKETS),(engine,ENGINES),(decision,STATUSES),(state,STATES)):
        if value!='All' and value not in allowed: raise ValueError('INVALID_FILTER')
    return [x for x in r['rows'] if all(v=='All' or x[k]==v for k,v in (('market',market),('engine',engine),('decision',decision),('state',state)))]

def render_preview(st):
    st.warning('Synthetic offline rehearsal only. No live research, production Neon queue, verified opportunities or purchase recommendations.')
    st.caption('This preview independently runs a disposable SQLite rehearsal; scheduled PostgreSQL evidence is a separate GitHub artifact, not a live dashboard feed. Dates and cost assumptions are fixed test fixtures.')
    r=report(); d=r['discovery']
    c=st.columns(4)
    for col,label,value in zip(c,('Keyword routes','Product assessments','Queue records','Verified opportunities'),(d['keyword_routes'],d['product_assessments'],len(r['rows']),0)): col.metric(label,value)
    c=st.columns(4)
    market=c[0].selectbox('Discovery market',['All',*MARKETS],key='p40g_market')
    engine=c[1].selectbox('Discovery engine',['All',*ENGINES],key='p40g_engine')
    decision=c[2].selectbox('Commercial decision',['All',*STATUSES],key='p40g_decision')
    state=c[3].selectbox('Queue state',['All',*STATES],key='p40g_state')
    rows=filtered(r,market=market,engine=engine,decision=decision,state=state)
    st.caption(f'{len(rows)} matching research records. Monetary values use the row currency except EUR capital columns. FBA only; FBM comparison remains outstanding.')
    columns=('market','engine','subject','source','currency','method','decision','state','priority','due','attempts','linked_price','baseline_contribution','severe_contribution','baseline_peak_eur','baseline_gap_eur','severe_gap_eur','reasons')
    import pandas as pd
    st.dataframe(pd.DataFrame([{k:('; '.join(x[k]) if k=='reasons' else x[k]) for k in columns} for x in rows],columns=columns),hide_index=True,use_container_width=True)
    st.markdown('**Simulated daily research allowance (all routes)**')
    st.bar_chart(pd.DataFrame(r['usage']).set_index('day')['units'])
    st.caption(f"Daily task limit: {r['daily_rehearsal_cap']}; duplicate entries prevented: {r['duplicates_prevented']}; simulated events: {r['events']}. These are not API tokens or costs.")
    st.markdown('**Mandatory outstanding development gates**')
    for gate in r['outstanding_gates']: st.write('• '+gate)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--postgres',action='store_true'); a=p.parse_args()
    print(json.dumps(report(postgres=a.postgres),indent=2,allow_nan=False))
