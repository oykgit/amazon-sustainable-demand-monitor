"""Offline product development and preliminary compliance screening.
Evidence contracts and provisional checklists only; no legal determinations,
provider access, live recommendations, communications or purchasing.
"""
from collections import Counter
import json
from hashlib import sha256
from phase43a_foundation import gate, day, require_text, FOOD_CONTACT, SAFETY, STRATEGIES
from phase43b_strategy import AS_OF
from phase43c_suppliers import assess as assess_supplier, sample
from phase33d_reviews import THEMES

COMMON=('listing_eligibility','product_safety','material_safety','labeling','traceability','responsible_operator','packaging_obligations','environmental_obligations','liability_insurance_assessment','market_specific_review')
SPECIFIC={'BRANDED_RESELLING':('authenticity','legitimate_sourcing','brand_authorization_assessment'), 'GENERIC':('unbranded_identity','ip_screening'), 'PRIVATE_LABEL':('trademark_screening','patent_screening','design_screening','copyright_screening','manufacturer_responsibilities','product_testing_assessment','barcode_assessment','brand_registry_assessment')}
MARKET={'UK':('uk_market_regulatory_review',),'IE':('irish_eu_market_regulatory_review',)}
FOOD=('food_contact_materials','food_contact_testing_assessment')
CROSS=('importer_responsibilities','cross_border_compliance_review')
CHECK_FIELDS={'market','strategy','method','product_id','reference_id','revision','supplier_id','quote_id','supplier_country','inventory_country','quote_fingerprint','check','status','kind','source','observed_on','valid_until'}
REVIEW_FIELDS={'market','reference_id','review_id','theme','kind','source','observed_on'}
ADVICE={'DURABILITY':'Prototype a more durable material or joint; compare durability tests.', 'PACKAGING':'Prototype protective, right-sized packaging and test transit damage.', 'INSTRUCTIONS':'Prototype clearer illustrated instructions and test usability.', 'SIZE':'Validate dimensions and communicate them accurately.', 'ACCESSORIES':'Assess whether useful accessories justify cost and packaging.', 'ASSEMBLY':'Prototype simpler assembly and validate usability.'}

def quote_fingerprint(quote):
    # Integrity binding, not a signature or proof of authenticity.
    return sha256(json.dumps(quote,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def check_plan(market,strategy,category,supplier_country,inventory_country):
    # Conservative planning questions, not a jurisdiction-specific legal rulebook.
    return sorted(set(COMMON+SPECIFIC[strategy]+MARKET.get(market,())+(FOOD if category in FOOD_CONTACT else ())+(CROSS if supplier_country!=inventory_country or inventory_country!=('GB' if market=='UK' else 'IE') else ())))

def feedback(market,reference,records,*,as_of):
    today=day(as_of); seen={}; conflicts=set(); invalid=0; duplicates=0; safety=False
    if type(records) is not list or len(records)>1000: raise ValueError('INVALID_REVIEW_BATCH')
    for r in records:
        try:
            if type(r) is not dict or set(r)!=REVIEW_FIELDS: raise ValueError('INVALID_FIELDS')
            if (r['market'],r['reference_id'])!=(market,reference): raise ValueError('SCOPE')
            if r['theme']=='SAFETY': safety=True
            if r['kind']!='SYNTHETIC' or r['theme'] not in THEMES: raise ValueError('UNSUPPORTED_EVIDENCE')
            for k in ('review_id','source'): require_text(r[k])
            if not r['review_id'].startswith('FIX-') or not 0<=(today-day(r['observed_on'])).days<=365: raise ValueError('INVALID_REVIEW')
            key=r['review_id']
            if key in seen:
                if seen[key]==r: duplicates+=1
                else: conflicts.add(key)
            else: seen[key]=dict(r)
        except (ValueError,TypeError,KeyError): invalid+=1
    usable=[r for k,r in seen.items() if k not in conflicts]
    counts=Counter(r['theme'] for r in usable)
    hypotheses=[dict(theme=t,observations=n,action=ADVICE[t],evidence=[r for r in usable if r['theme']==t],status='HYPOTHESIS_REQUIRES_PROTOTYPE_AND_TEST') for t,n in sorted(counts.items()) if t in ADVICE and n>=3]
    return dict(counts=dict(counts),hypotheses=hypotheses,invalid=invalid,duplicates=duplicates,conflicts=len(conflicts),safety_alert=safety,prevalence_verified=False,review_authenticity_verified=False)

def assess(market,strategy,method,target,reference,classifications,quotes,checks,reviews,*,as_of,revision,inventory_country,product_identity=None,spec_id=None,budget=750,reserve=20):
    require_text(revision)
    if type(inventory_country) is not str or len(inventory_country)!=2 or not inventory_country.isascii() or not inventory_country.isalpha() or inventory_country!=inventory_country.upper(): raise ValueError('INVALID_INVENTORY_COUNTRY')
    # Recompute supplier assessment from underlying inputs; never trust a caller's pass flag.
    supplier=assess_supplier(market,strategy,method,target,reference,classifications,quotes,as_of=as_of,product_identity=product_identity,spec_id=spec_id,budget=budget,reserve=reserve)
    result=dict(mode='SYNTHETIC_OFFLINE_ONLY',scope=supplier['scope'],revision=revision,inventory_country=inventory_country,supplier_status=supplier['status'],supplier_preference=supplier['offline_preference'],required_checks=[],missing=[],failed=[],feedback=None,development_plan=[],commercial_recommendation_allowed=False,legal_certification=False,purchase_quantity=0,**SAFETY)
    if supplier['status']!='OFFLINE_PREFERENCE': return dict(result,status='REJECT' if supplier['status']=='REJECT' else 'DEFER',reason='SUPPLIER_OR_ELIGIBILITY_GATE')
    pref=supplier['offline_preference']; quote=next(o['evidence'] for o in supplier['offers'] if all(o[k]==v for k,v in pref.items()))
    category=supplier['eligibility']['eligibility']['evidence'][0]['category']
    required=check_plan(market,strategy,category,quote['country'],inventory_country); result['required_checks']=required
    scope=dict(market=market,strategy=strategy,method=method,product_id=target,reference_id=reference,revision=revision,supplier_id=pref['supplier_id'],quote_id=pref['quote_id'],supplier_country=quote['country'],inventory_country=inventory_country,quote_fingerprint=quote_fingerprint(quote))
    if type(checks) is not list or len(checks)>1000: raise ValueError('INVALID_CHECK_BATCH')
    seen={}; conflicts=set(); invalid=0; failed=set(); today=day(as_of)
    for c in checks:
        try:
            if type(c) is not dict or set(c)!=CHECK_FIELDS or any(c[k]!=v for k,v in scope.items()) or c['check'] not in required: raise ValueError('CHECK_SCOPE')
            if c['status']=='FAIL': failed.add(c['check'])
            if c['kind']!='SYNTHETIC' or c['status'] not in ('PASS','FAIL','UNKNOWN'): raise ValueError('UNAUTHENTICATED_CHECK')
            require_text(c['source']); observed=day(c['observed_on']); expiry=day(c['valid_until'])
            if not 0<=(today-observed).days<=30 or expiry<today or expiry<observed: raise ValueError('STALE_CHECK')
            key=c['check']
            if key in seen and seen[key]!=c: conflicts.add(key)
            else: seen[key]=dict(c)
        except (ValueError,TypeError,KeyError): invalid+=1
    missing=set(required)-{k for k,v in seen.items() if v['status']=='PASS' and k not in conflicts}
    f=feedback(market,reference,reviews,as_of=as_of); result['feedback']=f
    if f['safety_alert']: missing.add('SAFETY_COMPLAINT_INVESTIGATION')
    if f['invalid'] or f['conflicts']: missing.add('REVIEW_EVIDENCE_RECONCILIATION')
    if strategy=='PRIVATE_LABEL' and not f['hypotheses']: missing.add('DIFFERENTIATION_EVIDENCE')
    # Hypotheses are never approval of a design. Do not prescribe copying reference products.
    plan=[]
    if strategy=='PRIVATE_LABEL':
        plan=[dict(task=t,status='DRAFT_REQUIRES_VERIFICATION') for t in ('Create independent product specification and sample test plan','Assess original brand name and trademark clearance','Obtain packaging quotes and compare material, protection and recyclability evidence','Verify labeling, barcode and brand registry requirements','Verify manufacturing responsibilities and product tests')]
        if not f['safety_alert'] and not f['invalid'] and not f['conflicts']:
            plan.extend(dict(task=h['action'],status=h['status'],evidence=h['evidence']) for h in f['hypotheses'])
    elif strategy=='GENERIC': plan=[dict(task='Verify unbranded identity, accurate listing, protective packaging and sample quality; assess branding costs separately',status='DRAFT_REQUIRES_VERIFICATION')]
    else: plan=[dict(task='Preserve genuine branded identity and packaging; verify listing eligibility and sourcing documents',status='DRAFT_REQUIRES_VERIFICATION')]
    result.update(missing=sorted(missing),failed=sorted(failed),invalid_checks=invalid,conflicting_checks=len(conflicts),check_evidence=[seen[k] for k in sorted(seen) if k not in conflicts],development_plan=plan,checklist_status='PROVISIONAL_NOT_LEGAL_RULES',review_hypothesis_threshold=3)
    return dict(result,status='REJECT' if failed else 'DEFER' if missing or invalid or conflicts else 'OFFLINE_SCREEN_READY',reason='MATERIAL_CHECK_FAILED' if failed else 'UNRESOLVED_EVIDENCE' if missing or invalid or conflicts else 'SYNTHETIC_CHECKS_ONLY')

def fixture(market='UK',strategy='PRIVATE_LABEL'):
    args,kw,q=sample(market,strategy); m,s,method,t,r,e=args
    revision='FIX-REV1'; inventory='GB' if m=='UK' else 'IE'
    scope=dict(market=m,strategy=s,method=method,product_id=t,reference_id=r,revision=revision,supplier_id=q['supplier_id'],quote_id=q['quote_id'],supplier_country=q['country'],inventory_country=inventory,quote_fingerprint=quote_fingerprint(q))
    checks=[dict(scope,check=k,status='PASS',kind='SYNTHETIC',source='fixture:43d',observed_on=AS_OF,valid_until=AS_OF) for k in check_plan(m,s,'KITCHEN_UTENSIL',q['country'],inventory)]
    reviews=[dict(market=m,reference_id=r,review_id=f'FIX-R{i}',theme='DURABILITY',kind='SYNTHETIC',source='fixture:43d',observed_on=AS_OF) for i in range(3)]
    return args,[q],checks,reviews,dict(kw,revision=revision,inventory_country=inventory)

def report():
    cases={}
    for m in ('UK','IE'):
        for s in STRATEGIES:
            a,q,c,r,k=fixture(m,s); cases[m+'_'+s]=assess(*a,q,c,r,**k)
    for name in ('missing','failed','safety','conflict','excluded','no_reviews','stale','wrong_revision','future_market'):
        a,q,c,r,k=fixture('US' if name=='future_market' else 'UK')
        if name=='missing': c.pop()
        if name=='failed': c[0]['status']='FAIL'
        if name=='safety': r[0]['theme']='SAFETY'
        if name=='conflict': c.append(dict(c[0],source='fixture:conflict'))
        if name=='excluded': a[-1][a[4]][0].update(category='PET_FOOD',intended_ingestion=True)
        if name=='no_reviews': r=[]
        if name=='stale': c[0]['observed_on']='2025-01-01'
        if name=='wrong_revision': c[0]['revision']='FIX-OLD'
        cases[name]=assess(*a,q,c,r,**k)
    return dict(phase='4.3D',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,counts=dict(Counter(c['status'] for c in cases.values())),remaining_gates=['AUTHORIZED_REVIEW_ACCESS','AUTHENTICATED_COMPLIANCE_EVIDENCE','CURRENT_JURISDICTION_AND_PRODUCT_RULES','SPECIALIST_IP_AND_SAFETY_VERIFICATION','PHYSICAL_SAMPLE_AND_TESTING','FINANCIAL_AND_LIVE_PATH_INTEGRATION'],**SAFETY)

if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
