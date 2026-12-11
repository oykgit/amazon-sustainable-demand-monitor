"""Offline launch advisory. Recompute upstream gates; never execute commercial actions."""
from collections import Counter
from copy import deepcopy
from decimal import Decimal as D, ROUND_CEILING
import hashlib
import json
from phase43a_foundation import SAFETY, STRATEGIES, METHODS, day, require_text, market_config
from phase43b_strategy import assess as strategy_assess, fixture as strategy_fixture, number, AS_OF
from phase43e_finance import assess as finance_assess, fixture as finance_fixture
from phase43d_development import quote_fingerprint
from phase33f_logistics import fx

ROUTES={'FBA':('SUPPLIER_TO_FBA','PREP_CENTRE_TO_FBA'), 'FBM':('SUPPLIER_FBM','THIRD_PARTY_FBM')}
COMMON=('service_identity','delivery_terms','tracking','loss_and_returns','inventory_handling','cross_border_review')
CHECKS={'SUPPLIER_TO_FBA':('amazon_inbound_requirements','supplier_preparation'), 'PREP_CENTRE_TO_FBA':('amazon_inbound_requirements','prep_centre_capability'), 'SUPPLIER_FBM':('dispatch_service','customer_returns'), 'THIRD_PARTY_FBM':('dispatch_service','customer_returns','third_party_capability')}
FIELDS=set(('route','kind','source','observed_on','valid_until','market','strategy','method','product_id','reference_id','revision','quote_fingerprint','cost_fingerprint','inventory_country','supplier_country','service_id','service_country','quantity','lead_days','freight','preparation','fulfilment','storage_batch','checks','market_currency','eur_per_market_currency','fx_date'))

def fingerprint(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def tasks(strategy, method, route):
    # Sequential dependency chain is deliberately conservative; all tasks require real evidence.
    seq=[('supplier','Verify supplier identity, commercial quotation and terms'),('sample_request','Request sample terms and obtain owner approval before any sample purchase'),('sample_inspection','Inspect physical sample and record results'),('compliance','Verify applicable safety, legal, tax, intellectual property and labeling requirements'),('specification','Approve product specification and quality criteria')]
    seq += {'BRANDED_RESELLING':[('authenticity','Verify genuine stock, invoices, existing ASIN and listing eligibility; preserve original branding and packaging')], 'GENERIC':[('generic_identity','Verify genuinely unbranded identity, generic listing eligibility and accurate packaging')], 'PRIVATE_LABEL':[('brand','Approve original brand and verify trademark, design, patent and barcode requirements'),('packaging','Approve packaging, labeling and manufacturing sample; verify producer obligations')]}[strategy]
    seq += [('logistics','Verify '+route+' service, transport terms, inventory location, returns and total fees'),('finance','Recalculate all costs, taxes, exchange rates, inventory quantity, reserve and downside results with current evidence'),('owner','Obtain explicit owner approval for final product, supplier, amount and purchase quantity'),('purchase','Owner places approved initial order; monitor must not transmit purchase'),('inventory','Arrange approved transport, preparation and inventory receipt'),('listing','Verify existing listing eligibility and prepare accurate offer' if strategy=='BRANDED_RESELLING' else 'Prepare original accurate listing, title, description and keyword research'),('photography','Verify image rights and obtain accurate product and packaging photographs'),('pricing','Validate local selling price and minimum viable price against current fees and competition'),('advertising','Prepare capped advertising plan and obtain separate owner approval'),('launch','Verify inventory availability and owner approval before listing or advertising activation'),('monitor','Connect authorized sales, inventory, returns and advertising evidence for post-launch monitoring')]
    return [dict(id=k,action=v,depends_on=[seq[i-1][0]] if i else [],status='BLOCKED_PENDING_REAL_EVIDENCE',execution_allowed=False) for i,(k,v) in enumerate(seq)]

def assess(args,quotes,checks,reviews,cost,claim,route,*,as_of,revision,inventory_country,product_identity=None,spec_id=None,budget=750,reserve=20):
    result=dict(mode='SYNTHETIC_OFFLINE_ONLY',status='DEFER',reason='INVALID_OR_MISSING_INPUT',plan=[],pricing=None,finance=None,route=None,launch_ready=False,commercial_recommendation_allowed=False,purchase_quantity=0,owner_approval_verified=False,listing_writes=0,advertising_writes=0,communications_sent=0,**SAFETY)
    try:
        m,s,method,t,r,classes=args
        fin=finance_assess(args,quotes,checks,reviews,cost,as_of=as_of,revision=revision,inventory_country=inventory_country,product_identity=product_identity,spec_id=spec_id,budget=budget,reserve=reserve)
        result.update(scope=fin['scope'],finance_status=fin['status'])
        if fin['status']!='OFFLINE_FINANCIAL_CANDIDATE': return dict(result,status='REJECT' if fin['status']=='REJECT' else 'DEFER',reason='FINANCE_OR_UPSTREAM_GATE')
        c=deepcopy(claim)
        if type(c) is not dict: return dict(result,reason='STRATEGY_EVIDENCE_MISSING')
        c['finance']=fin['finance']
        st=strategy_assess(m,s,method,t,r,classes.get(t,[]),c,as_of=as_of,budget=budget,reserve=reserve)
        if st['decision']!='OFFLINE_CANDIDATE': return dict(result,status='REJECT' if st['decision']=='REJECT' else 'DEFER',reason='STRATEGY_GATE')
        q=fin['quote']; today=day(as_of)
        if type(route) is not dict or set(route)!=FIELDS: return dict(result,reason='ROUTE_EVIDENCE_MISSING_OR_INVALID')
        expected=dict(market=m,strategy=s,method=method,product_id=t,reference_id=r,revision=revision,quote_fingerprint=quote_fingerprint(q),cost_fingerprint=fingerprint(cost),inventory_country=inventory_country,supplier_country=q['country'],market_currency=market_config(m)['currency'],quantity=q['quantity'],lead_days=q['lead_days'])
        if any(route[k]!=v or type(route[k]) is not type(v) for k,v in expected.items()) or route['kind']!='SYNTHETIC' or route['route'] not in ROUTES[method]: return dict(result,reason='ROUTE_SCOPE_MISMATCH')
        for k in ('source','service_id'): require_text(route[k])
        if not route['service_id'].startswith('FIX-') or route['service_country']!=inventory_country: return dict(result,reason='SERVICE_LOCATION_UNRESOLVED')
        if not 0<=(today-day(route['observed_on'])).days<=30 or day(route['valid_until'])<today or day(route['valid_until'])<day(route['observed_on']): return dict(result,reason='STALE_ROUTE')
        required=set(COMMON+CHECKS[route['route']]); evidence=route['checks']
        if type(evidence) is not dict or set(evidence)-required or any(v not in ('PASS','FAIL','UNKNOWN') for v in evidence.values()): return dict(result,reason='INVALID_ROUTE_CHECKS')
        if 'FAIL' in evidence.values(): return dict(result,status='REJECT',reason='ROUTE_CHECK_FAILED')
        if any(evidence.get(k)!='PASS' for k in required): return dict(result,reason='ROUTE_CHECK_MISSING')
        # Route charges are already in the selected quote and financial cost model. Reconcile, never add again.
        for k,v in {'freight':q['freight'],'preparation':q['preparation'],'fulfilment':cost['fulfilment'],'storage_batch':cost['storage_batch']}.items():
            if number(route[k])!=number(v): return dict(result,reason='ROUTE_COST_NOT_RECONCILED')
        rate=fx(route['eur_per_market_currency'])
        if rate is None or (route['market_currency']=='EUR' and rate!=1) or not 0<=(today-day(route['fx_date'])).days<=1: return dict(result,reason='MARKET_FX_UNRESOLVED')
        if any(fin[x]['break_even_price'] is None for x in ('base','downside')): return dict(result,reason='BREAK_EVEN_UNRESOLVED')
        def local(v): return str((D(v)/rate).quantize(D('.01'),rounding=ROUND_CEILING))
        minimum=max(D(fin[x]['break_even_price']) for x in ('base','downside'))
        result.update(route=deepcopy(route),finance=fin['finance'],pricing=dict(currency=route['market_currency'],illustrative_price=local(fin['base']['price']),illustrative_downside_break_even=local(minimum),basis='SYNTHETIC_EUR_CONVERSION_NOT_LIVE_PRICE'),plan=tasks(s,method,route['route']),supplier_id=q['supplier_id'],quote_id=q['quote_id'],quotation_quantity=q['quantity'],advertising=dict(status='DRAFT_REQUIRES_OWNER_APPROVAL',baseline_percent=cost['advertising_percent'],basis='SYNTHETIC_RATE_NOT_CAMPAIGN_BUDGET'),route_cost_basis='FREIGHT_PREPARATION_IN_QUOTE_CURRENCY_FULFILMENT_STORAGE_IN_EUR_ALREADY_IN_FINANCE',status='OFFLINE_LAUNCH_PLAN',reason='SYNTHETIC_ONLY')
        return result
    except (ValueError,TypeError,KeyError,ArithmeticError,AttributeError,IndexError,StopIteration): return result

def compare(args, alternatives, claim, *, as_of,budget=750,reserve=20):
    """Compare both routes for one strategy/method, each with its own quote and cost evidence."""
    m,s,method,t,r,classes=args
    out=dict(scope=dict(market=m,strategy=s,method=method,product_id=t,reference_id=r),alternatives=[],offline_preference=None,status='DEFER',reason='MISSING_ROUTE_ALTERNATIVES',commercial_recommendation_allowed=False,purchase_quantity=0,launch_ready=False,**SAFETY)
    if type(alternatives) is not dict or set(alternatives)!=set(ROUTES[method]): return out
    for name in ROUTES[method]:
        try:
            q,ch,rv,c,route,kw=alternatives[name]
            if route['route']!=name or set(kw)!={'revision','inventory_country','product_identity','spec_id'}: return out
            out['alternatives'].append(assess(args,q,ch,rv,c,claim,route,as_of=as_of,budget=budget,reserve=reserve,**kw))
        except (ValueError,TypeError,KeyError): return out
    rows=out['alternatives']; valid=[x for x in rows if x['status']=='OFFLINE_LAUNCH_PLAN']
    if any(x['status']=='DEFER' for x in rows): return dict(out,reason='UNRESOLVED_ROUTE')
    if not valid: return dict(out,status='REJECT',reason='NO_ELIGIBLE_ROUTE')
    if len({x['finance']['quantity'] for x in valid})>1: return dict(out,reason='QUANTITIES_NOT_COMPARABLE')
    def rank(x):
        f=x['finance']; return (D(f['downside_profit'])/D(f['peak_cash']),D(f['downside_profit']),-D(f['peak_cash']))
    valid.sort(key=rank,reverse=True)
    if len(valid)>1 and rank(valid[0])==rank(valid[1]): return dict(out,reason='TIED_ROUTES')
    return dict(out,status='OFFLINE_ROUTE_PREFERENCE',reason='PROVISIONAL_DOWNSIDE_RETURN_THEN_PROFIT_THEN_CASH',offline_preference=valid[0]['route']['route'])

def fixture(m='UK',s='GENERIC',method='FBA',route_name=None):
    a,q,ch,rv,c,kw=finance_fixture(m,s,method); route_name=route_name or ROUTES[method][0]; quote=q[0]
    claim=strategy_fixture(m)[4][s,method]
    route=dict(route=route_name,kind='SYNTHETIC',source='fixture:43f',observed_on=AS_OF,valid_until=AS_OF,market=m,strategy=s,method=method,product_id=a[3],reference_id=a[4],revision=kw['revision'],quote_fingerprint=quote_fingerprint(quote),cost_fingerprint=fingerprint(c),inventory_country=kw['inventory_country'],supplier_country=quote['country'],service_id='FIX-SERVICE',service_country=kw['inventory_country'],quantity=quote['quantity'],lead_days=quote['lead_days'],freight=quote['freight'],preparation=quote['preparation'],fulfilment=c['fulfilment'],storage_batch=c['storage_batch'],checks={k:'PASS' for k in COMMON+CHECKS[route_name]},market_currency=market_config(m)['currency'],eur_per_market_currency='1.20' if m=='UK' else '1',fx_date=AS_OF)
    return a,q,ch,rv,c,claim,route,kw

def comparison_fixture(m='UK',s='GENERIC',method='FBA'):
    alternatives={}
    for i,name in enumerate(ROUTES[method]):
        a,q,ch,rv,c,claim,route,kw=fixture(m,s,method,name)
        c['fulfilment']=str(3+i); route.update(fulfilment=c['fulfilment'],cost_fingerprint=fingerprint(c))
        alternatives[name]=(q,ch,rv,c,route,{k:v for k,v in kw.items() if k!='as_of'})
    return a,alternatives,claim

def report():
    cases=[]; comparisons=[]
    for m in ('UK','IE'):
        for s in STRATEGIES:
            for method in METHODS:
                for name in ROUTES[method]:
                    *a,kw=fixture(m,s,method,name); cases.append(assess(*a,**kw))
                comparisons.append(compare(*comparison_fixture(m,s,method),as_of=AS_OF))
    return dict(phase='4.3F',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,comparisons=comparisons,counts=dict(Counter(x['status'] for x in cases)),comparison_counts=dict(Counter(x['status'] for x in comparisons)),remaining_gates=['AUTHENTICATED_LOGISTICS_AND_PREP_CENTRE_QUOTES','REAL_PRODUCT_SAMPLES_AND_COMPLIANCE','FULL_FINANCIAL_INTEGRATION_AND_PORTFOLIO_LIMITS','LIVE_LISTING_AND_ADVERTISING_DATA','OWNER_APPROVAL_AND_LIVE_PATH_INTEGRATION','JOINT_STRATEGY_ROUTE_OPTIMIZATION'],**SAFETY)

if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
