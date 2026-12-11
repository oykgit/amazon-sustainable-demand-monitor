"""Offline supplier discovery plans, scoped quote assessment and draft enquiries.
No network transport, communications, persistence or commercial authorization.
"""
from collections import Counter
from decimal import Decimal, ROUND_CEILING
import json
from phase43a_foundation import gate, scope, business, day, require_text, SAFETY, STRATEGIES
from phase43b_strategy import number, fixture, AS_OF
from phase33e_suppliers import identity
from phase33f_logistics import fx

COMMON=('business_identity','trading_documents','quality_evidence','delivery_evidence','payment_security','compliance_documents','specification_match')
SPECIFIC={'BRANDED_RESELLING':('authenticity','legitimate_distribution','invoice_available'), 'GENERIC':('genuinely_unbranded',), 'PRIVATE_LABEL':('manufacturing_capability','own_brand_permission','customization_capability')}
ROLES={'BRANDED_RESELLING':('WHOLESALER','DISTRIBUTOR','MANUFACTURER'), 'GENERIC':('WHOLESALER','MANUFACTURER'), 'PRIVATE_LABEL':('MANUFACTURER',)}
COSTS=('freight','duty','preparation','packaging','branding','samples','testing','other','vat_cash')
FIELDS=set(('market','strategy','method','product_id','reference_id','supplier_id','quote_id','company','country','role','kind','source','observed_on','valid_until','currency','fx_rate','fx_date','identity','spec_id','quantity','moq','unit_price','lead_days','checks')+COSTS)

def cents(x): return str(x.quantize(Decimal('.01'),rounding=ROUND_CEILING))

def enquiry(strategy,target,spec_id,ident,missing=()):
    details={'BRANDED_RESELLING':'Confirm genuine branded stock, exact GTIN, pack size, legitimate distribution and commercial invoices.', 'GENERIC':'Confirm genuinely unbranded stock, materials, dimensions, specifications and absence of third-party branding.', 'PRIVATE_LABEL':'Confirm own-brand manufacturing, customization, tooling, packaging, labeling, sample approval and production lead times.'}[strategy]
    return dict(status='DRAFT_NOT_SENT',strategy=strategy,product_id=target,specification_id=spec_id,identity=ident,requested_fields=list(missing),subject='Request for quotation and product sample information',body=details+' Please provide MOQ and quantity-tier prices, currency, freight, duties and taxes where applicable, delivery terms, payment terms, certification and trading documents. No order is placed.',sample_request='Please confirm sample availability, sample price, delivery cost and sample lead time. No sample order is placed.')
def assess(market,strategy,method,target,reference,classifications,quotes,*,as_of,product_identity=None,spec_id=None,budget=750,reserve=20):
    s=scope(market,strategy,method,target,reference_id=reference,budget=budget,reserve=reserve)
    if type(classifications) is not dict: raise ValueError('INVALID_CLASSIFICATIONS')
    g=gate(market,strategy,method,target,classifications.get(target,[]),stage='SUPPLIER_MATCH',as_of=as_of,reference_id=reference)
    ref=gate(market,'BRANDED_RESELLING',method,reference,classifications.get(reference,[]),stage='SUPPLIER_MATCH',as_of=as_of,reference_id=reference)
    result=dict(scope=s,eligibility=g,reference_eligibility=ref,mode='SYNTHETIC_OFFLINE_ONLY',offers=[],drafts=[],discovery_plans=[],offline_preference=None,commercial_recommendation_allowed=False,purchase_quantity=0,communications_sent=0,**SAFETY)
    if not g['offline_analysis_allowed'] or not ref['offline_analysis_allowed']:
        return dict(result,status='REJECT' if 'EXCLUDED' in (g['status'],ref['status']) else 'DEFER',reason='ELIGIBILITY_BLOCKED')
    ident=identity(product_identity) if strategy=='BRANDED_RESELLING' and product_identity is not None else None
    if strategy=='BRANDED_RESELLING' and (ident is None or any(v is None or v=='' for v in ident.values())): return dict(result,status='DEFER',reason='EXACT_IDENTITY_REQUIRED')
    if strategy!='BRANDED_RESELLING': require_text(spec_id)
    result['discovery_plans']=[dict(role=r,market=market,preferred_country='GB' if market=='UK' else 'IE',other_countries_allowed=True,product_id=target,spec_id=spec_id,identity=ident,status='NOT_EXECUTED_AUTHORIZED_PROVIDER_REQUIRED') for r in ROLES[strategy]]
    if type(quotes) is not list or len(quotes)>1000: raise ValueError('INVALID_QUOTE_BATCH')
    unique={}; conflicts=set(); duplicates=0; invalid=0
    for q in quotes:
        if type(q) is not dict or set(q)!=FIELDS or any(type(q[k]) is not str or not q[k].startswith('FIX-') for k in ('supplier_id','quote_id')):
            invalid+=1; continue
        key=(q['supplier_id'],q['quote_id'])
        if key in unique:
            if unique[key]==q: duplicates+=1
            else: conflicts.add(key)
        else: unique[key]=q
    usable=Decimal(business(budget,reserve)['available_eur']); required=set(COMMON+SPECIFIC[strategy]); today=day(as_of)
    for key,q in sorted(unique.items()):
        hard=[]; missing=[]; cash=None; normalized=None
        try:
            if key in conflicts: raise ValueError('CONFLICTING_QUOTE')
            if tuple(q[k] for k in ('market','strategy','method','product_id','reference_id'))!=(market,strategy,method,target,reference): raise ValueError('QUOTE_SCOPE_MISMATCH')
            if q['kind']!='SYNTHETIC': raise ValueError('REAL_QUOTE_NOT_AUTHENTICATED')
            for k in ('company','source'): require_text(q[k])
            if type(q['country']) is not str or len(q['country'])!=2 or not q['country'].isascii() or not q['country'].isalpha() or q['country']!=q['country'].upper(): raise ValueError('INVALID_COUNTRY')
            if q['role'] not in ROLES[strategy]: hard.append('UNSUITABLE_SUPPLIER_ROLE')
            if not 0<=(today-day(q['observed_on'])).days<=30 or day(q['valid_until'])<today or day(q['valid_until'])<day(q['observed_on']): missing.append('QUOTE_STALE_OR_INVALID_DATE')
            if strategy=='BRANDED_RESELLING':
                if q['identity'] is None: missing.append('IDENTITY_MISSING')
                else:
                    qi=identity(q['identity'])
                    for k,v in ident.items():
                        if qi[k] is None or qi[k]=='': missing.append('IDENTITY_'+k.upper()+'_MISSING')
                        elif qi[k]!=v: hard.append('IDENTITY_'+k.upper()+'_MISMATCH')
            elif q['spec_id']!=spec_id: hard.append('SPECIFICATION_SCOPE_MISMATCH')
            checks=q['checks']
            if type(checks) is not dict or set(checks)-required or any(v not in ('PASS','FAIL','UNKNOWN') for v in checks.values()): raise ValueError('INVALID_CHECKS')
            for k in required:
                if checks.get(k)=='FAIL': hard.append(k.upper()+'_FAIL')
                elif checks.get(k)!='PASS': missing.append(k.upper()+'_MISSING')
            for k in ('quantity','moq','lead_days'):
                v=q[k]
                if v is None: missing.append(k.upper()+'_MISSING')
                elif type(v) is not int or not 1<=v<=100000: raise ValueError('INVALID_'+k.upper())
            if q['quantity'] is not None and q['moq'] is not None and q['quantity']<q['moq']: hard.append('BELOW_MOQ')
            if q['currency'] not in ('GBP','EUR','USD'): raise ValueError('UNSUPPORTED_QUOTE_CURRENCY')
            rate=fx(q['fx_rate'])
            if q['currency']=='EUR' and rate!=1: raise ValueError('EUR_RATE_MUST_BE_ONE')
            if rate is None or q['fx_date'] is None or not 0<=(today-day(q['fx_date'])).days<=1: missing.append('FX_MISSING_OR_STALE')
            vals={}
            for k in ('unit_price',)+COSTS:
                if q[k] is None: missing.append(k.upper()+'_MISSING')
                else:
                    vals[k]=number(q[k])
                    if vals[k]<0 or (k=='unit_price' and vals[k]==0): raise ValueError('INVALID_COST')
            if len(vals)==len(COSTS)+1 and q['quantity'] is not None and rate is not None and 'FX_MISSING_OR_STALE' not in missing:
                cash=(vals['unit_price']*q['quantity']+sum(vals[k] for k in COSTS))*rate
                normalized=cents(cash)
                if cash>usable: missing.append('SOURCING_CAPITAL_LIMIT')
        except (ValueError,TypeError,KeyError,ArithmeticError) as e:
            missing.append('INVALID_OR_UNSCOPED_QUOTE'); cash=None; normalized=None
        status='REJECT' if hard else 'DEFER' if missing else 'OFFLINE_QUOTE_CANDIDATE'
        result['offers'].append(dict(supplier_id=key[0],quote_id=key[1],status=status,hard_flags=sorted(set(hard)),missing=sorted(set(missing)),sourcing_cash_eur=normalized,quantity=q['quantity'] if type(q['quantity']) is int else None,lead_days=q['lead_days'] if type(q['lead_days']) is int else None,evidence=q if status=='OFFLINE_QUOTE_CANDIDATE' else None))
        if status=='DEFER' and 'INVALID_OR_UNSCOPED_QUOTE' not in missing:
            result['drafts'].append(dict(enquiry(strategy,target,spec_id,ident,sorted(set(missing))),supplier_id=key[0],quote_id=key[1]))
    candidates=[r for r in result['offers'] if r['status']=='OFFLINE_QUOTE_CANDIDATE']
    # Compare identical quantities only; do not reward smaller orders by total cost.
    candidates.sort(key=lambda r:(Decimal(r['sourcing_cash_eur']),r['lead_days']))
    if not quotes: result['drafts'].append(enquiry(strategy,target,spec_id,ident))
    reason='NO_COMPLETE_QUOTE'; status='DEFER'
    if invalid or conflicts or any(r['status']=='DEFER' for r in result['offers']): reason='UNRESOLVED_QUOTES'
    elif candidates and len({r['quantity'] for r in candidates})!=1: reason='QUANTITIES_NOT_COMPARABLE'
    elif len(candidates)>1 and (candidates[0]['sourcing_cash_eur'],candidates[0]['lead_days'])==(candidates[1]['sourcing_cash_eur'],candidates[1]['lead_days']): reason='TIED_QUOTES'
    elif candidates:
        result['offline_preference']={k:candidates[0][k] for k in ('supplier_id','quote_id')}; reason='LOWEST_SYNTHETIC_SOURCING_CASH_THEN_LEAD_TIME'; status='OFFLINE_PREFERENCE'
    elif result['offers'] and all(r['status']=='REJECT' for r in result['offers']): status='REJECT'; reason='NO_ELIGIBLE_QUOTE'
    return dict(result,status=status,reason=reason,duplicate_quotes=duplicates,conflicting_quotes=len(conflicts),invalid_quotes=invalid,available_eur=str(usable),cost_basis='SOURCING_CASH_ONLY_NOT_FULL_LAUNCH_COST')

def sample(market='UK',strategy='GENERIC'):
    m,r,t,e,_=fixture(market); target=t[strategy]; ident=dict(brand='Fixture Brand',model='X1',variant='Blue',pack_count=1,gtin='4006381333931'); spec='FIX-SPEC'
    q=dict(market=m,strategy=strategy,method='FBA',product_id=target,reference_id=r,supplier_id='FIX-S1',quote_id='FIX-Q1',company='Synthetic supplier',country='GB',role=ROLES[strategy][-1],kind='SYNTHETIC',source='fixture:43c',observed_on=AS_OF,valid_until=AS_OF,currency='EUR',fx_rate='1',fx_date=AS_OF,identity=ident if strategy=='BRANDED_RESELLING' else None,spec_id=spec if strategy!='BRANDED_RESELLING' else None,quantity=50,moq=25,unit_price='3',lead_days=10,checks={k:'PASS' for k in COMMON+SPECIFIC[strategy]},**{k:'10' for k in COSTS})
    return (m,strategy,'FBA',target,r,e),dict(as_of=AS_OF,product_identity=ident,spec_id=spec),q

def report():
    cases=[]
    for m in ('UK','IE'):
        for s in STRATEGIES:
            args,kw,q=sample(m,s); cases.append(assess(*args,[q,dict(q,supplier_id='FIX-S2',quote_id='FIX-Q2',unit_price='4')],**kw))
    for scenario in ('missing','expensive','conflict','excluded','empty'):
        args,kw,q=sample(); qs=[q]
        if scenario=='missing': q['unit_price']=None
        if scenario=='expensive': q['unit_price']='100'
        if scenario=='conflict': qs.append(dict(q,unit_price='4'))
        if scenario=='excluded': args[-1][args[4]][0].update(category='PET_FOOD',intended_ingestion=True)
        if scenario=='empty': qs=[]
        cases.append(assess(*args,qs,**kw))
    return dict(phase='4.3C',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,counts=dict(Counter(x['status'] for x in cases)),remaining_gates=['AUTHORIZED_SUPPLIER_DISCOVERY','AUTHENTICATED_QUOTATIONS','PHYSICAL_SAMPLE_AND_COMPLIANCE_VERIFICATION','FULL_FINANCIAL_INTEGRATION','LIVE_PATH_INTEGRATION'],communications_sent=0,**SAFETY)

if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
