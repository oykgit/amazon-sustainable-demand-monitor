"""Phase 4.3A: additive, offline commercial contracts and fail-closed eligibility.
No network, persistence, provider activation, purchasing or legal certification.
Classification inputs are structured claims, not independently authenticated facts.
"""
from collections import Counter
from datetime import date
from decimal import Decimal
from enum import Enum
import json


class Strategy(str, Enum):
    BRANDED_RESELLING = 'BRANDED_RESELLING'
    GENERIC = 'GENERIC'
    PRIVATE_LABEL = 'PRIVATE_LABEL'


STRATEGIES = tuple(s.value for s in Strategy)
METHODS = ('FBA', 'FBM')
OUTCOMES = (*STRATEGIES, 'REJECT', 'DEFER')
STAGES = ('DISCOVERY', 'SUPPLIER_MATCH', 'RANKING', 'PROFITABILITY', 'PURCHASE_RECOMMENDATION', 'REPLENISHMENT')
EVIDENCE_TYPES = ('VERIFIED', 'PROVIDER_REPORTED', 'CALCULATED', 'ESTIMATED', 'ASSUMPTION', 'SYNTHETIC', 'MISSING', 'OUTDATED')
MARKETS = {
    'UK': ('amazon.co.uk', 'GBP', 'PRIMARY'),
    'IE': ('amazon.ie', 'EUR', 'SECONDARY'),
    'US': ('amazon.com', 'USD', 'FUTURE'),
    'DE': ('amazon.de', 'EUR', 'FUTURE'),
    'FR': ('amazon.fr', 'EUR', 'FUTURE'),
    'ES': ('amazon.es', 'EUR', 'FUTURE'),
    'IT': ('amazon.it', 'EUR', 'FUTURE'),
}
# Explicit controlled taxonomy. Unknown categories do not default to eligible.
EXCLUDED = frozenset('FOOD GROCERIES BEVERAGE TEA COFFEE VITAMIN DIETARY_SUPPLEMENT HERBAL_REMEDY NUTRITION PROTEIN_POWDER SPORTS_NUTRITION EDIBLE_OIL SPICE FOOD_INGREDIENT MEDICINE ORAL_PRODUCT PET_FOOD ANIMAL_TREAT ANIMAL_SUPPLEMENT OTHER_INGESTIBLE'.split())
NON_INGESTIBLE = frozenset('KITCHEN_UTENSIL FOOD_CONTACT_CONTAINER HOME_STORAGE OFFICE_ACCESSORY GARDEN_ACCESSORY PET_ACCESSORY OTHER_NON_INGESTIBLE'.split())
FOOD_CONTACT = frozenset({'KITCHEN_UTENSIL', 'FOOD_CONTACT_CONTAINER'})
MARKET_FIELDS = ('marketplace_id', 'provider_coverage', 'data_providers', 'fx_source', 'exchange_rates', 'tax_rules', 'vat_sales_tax', 'customs_duties', 'supplier_networks', 'fulfilment_fees', 'preparation_costs', 'compliance_rules', 'advertising_costs', 'seasonality_rules', 'product_restrictions', 'regulatory_obligations', 'product_identifier_rules')
SAFETY = dict(network_requests=0, paid_calls=0, database_writes=0, verified_opportunities=0, live_authorized=False, purchases_enabled=False, production_ready=False)
EVIDENCE_FIELDS = {'market','product_id','category','intended_ingestion','kind','source','observed_on'}


def require_text(value):
    if type(value) is not str or not value.strip() or len(value)>512 or not value.isprintable() or value != value.strip():
        raise ValueError('INVALID_TEXT')
    return value


def day(value):
    if type(value) is not str:
        raise ValueError('INVALID_DATE')
    d = date.fromisoformat(value)
    if d.isoformat() != value:
        raise ValueError('INVALID_DATE')
    return d


def business(budget=750, reserve=20):
    if type(budget) is not int or not 500 <= budget <= 1000 or type(reserve) is not int or not 0 <= reserve <= 50:
        raise ValueError('INVALID_BUDGET_POLICY')
    return dict(establishment='IE', management='IE', structure='SOLE_TRADER_PENDING_CONFIRMATION', reporting_currency='EUR', budget_eur=budget, reserve_percent=reserve, available_eur=str(Decimal(budget)*(100-reserve)/100), purchasing_authority='OWNER', **SAFETY)


def market_config(market, *, settings=None):
    if type(market) is not str or market not in MARKETS:
        raise ValueError('UNKNOWN_MARKET')
    domain, currency, priority = MARKETS[market]
    # Optional configuration references are not verified data or activation authority.
    config = {k:None for k in MARKET_FIELDS}
    if settings is not None:
        if type(settings) is not dict or set(settings)-set(MARKET_FIELDS):
            raise ValueError('INVALID_MARKET_SETTINGS')
        for k,v in settings.items():
            config[k] = None if v is None else require_text(v)
    return dict(market=market, domain=domain, currency=currency, priority=priority,
                research_scope='OFFLINE_ONLY' if priority!='FUTURE' else 'FUTURE_DISABLED',
                configuration=config, configuration_verified=False, **SAFETY)


def scope(market, strategy, method, product_id, *, reference_id=None, supplier_country=None, inventory_country=None, budget=750, reserve=20):
    m=market_config(market)
    if type(strategy) is not str or strategy not in STRATEGIES or type(method) is not str or method not in METHODS:
        raise ValueError('INVALID_COMMERCIAL_SCOPE')
    product_id=require_text(product_id)
    if reference_id is not None:
        reference_id=require_text(reference_id)
        if strategy!='BRANDED_RESELLING' and reference_id==product_id:
            raise ValueError('REFERENCE_IS_NOT_PROPOSED_PRODUCT')
        if strategy=='BRANDED_RESELLING' and reference_id!=product_id:
            raise ValueError('RESALE_IDENTITY_MISMATCH')
    for country in (supplier_country,inventory_country):
        if country is not None and (type(country) is not str or len(country)!=2 or not country.isascii() or not country.isalpha() or country!=country.upper()):
            raise ValueError('INVALID_COUNTRY_CODE')
    return dict(market=market,currency=m['currency'],strategy=strategy,method=method,product_id=product_id,reference_id=reference_id,supplier_country=supplier_country,inventory_country=inventory_country,business=business(budget,reserve),research_scope=m['research_scope'],**SAFETY)


def eligibility(market, product_id, evidence, *, as_of):
    """Deny ingestion; only explicit, consistent synthetic classifications pass offline.
    Caller claims never establish real eligibility. Do not infer safety from product names.
    All claims must be scoped to the actual product, not the reference listing.
    """
    market_config(market); require_text(product_id); now=day(as_of)
    result=dict(market=market,product_id=product_id,policy='NON_INGESTIBLE_ONLY_V1',as_of=as_of,eligible_for_commercial_recommendation=False,compliance_verified=False,**SAFETY)
    if type(evidence) not in (tuple,list) or len(evidence)>100:
        return dict(result,status='WITHHELD',reasons=['INVALID_EVIDENCE_BATCH'],evidence=[])
    rows=[]; issues=set(); excluded=False; categories=set(); flags=set(); positive=[]
    for e in evidence:
        try:
            if type(e) is not dict or set(e)!=EVIDENCE_FIELDS:
                raise ValueError('INVALID_EVIDENCE_FIELDS')
            if e['market']!=market or e['product_id']!=product_id:
                raise ValueError('EVIDENCE_SCOPE_MISMATCH')
            kind=e['kind']; category=e['category']; ingestion=e['intended_ingestion']
            if type(kind) is not str or kind not in EVIDENCE_TYPES or type(category) is not str:
                raise ValueError('INVALID_EVIDENCE_TYPE')
            if ingestion is not None and type(ingestion) is not bool:
                raise ValueError('INVALID_INGESTION_FLAG')
            require_text(e['source']); observed=day(e['observed_on'])
            if observed>now:
                raise ValueError('FUTURE_EVIDENCE')
            rows.append(dict(e)); categories.add(category); flags.add(ingestion)
            if category in EXCLUDED or ingestion is True:
                excluded=True
            if category not in EXCLUDED|NON_INGESTIBLE:
                issues.add('UNKNOWN_CATEGORY')
            if ingestion is None:
                issues.add('INGESTION_CLASSIFICATION_UNKNOWN')
            if kind!='SYNTHETIC':
                issues.add('REAL_CLASSIFICATION_NOT_AUTHENTICATED')
            if (now-observed).days>30 or kind=='OUTDATED':
                issues.add('STALE_CLASSIFICATION')
            if kind=='SYNTHETIC' and ingestion is False and category in NON_INGESTIBLE:
                positive.append(e)
        except (ValueError,TypeError,KeyError):
            issues.add('INVALID_OR_UNSCOPED_EVIDENCE')
    if len(categories)>1 or len(flags)>1:
        issues.add('CONFLICTING_CLASSIFICATION')
    if excluded:
        return dict(result,status='EXCLUDED',reasons=sorted(issues|{'INGESTIBLE_PROHIBITED'}),evidence=rows)
    if not positive:
        issues.add('EXPLICIT_NON_INGESTIBLE_EVIDENCE_REQUIRED')
    if issues:
        return dict(result,status='WITHHELD',reasons=sorted(issues),evidence=rows)
    return dict(result,status='OFFLINE_ELIGIBLE',reasons=['SYNTHETIC_CLASSIFICATION_ONLY']+(['FOOD_CONTACT_COMPLIANCE_REQUIRED'] if categories&FOOD_CONTACT else ['COMPLIANCE_VERIFICATION_REQUIRED']),evidence=rows)


def gate(market, strategy, method, product_id, evidence, *, stage, as_of, reference_id=None):
    """Shared entry guard for all expanded commercial stages; no approval token.
    Each invocation re-evaluates the underlying classification evidence.
    """
    if type(stage) is not str or stage not in STAGES:
        raise ValueError('INVALID_STAGE')
    s=scope(market,strategy,method,product_id,reference_id=reference_id)
    e=eligibility(market,product_id,evidence,as_of=as_of)
    status=e['status']
    if status=='OFFLINE_ELIGIBLE' and s['research_scope']=='FUTURE_DISABLED':
        status='MARKET_DISABLED'
    if status=='OFFLINE_ELIGIBLE' and stage in ('PURCHASE_RECOMMENDATION','REPLENISHMENT'):
        status='COMMERCIAL_ACTION_BLOCKED'
    return dict(scope=s,stage=stage,status=status,eligibility=e,offline_analysis_allowed=status=='OFFLINE_ELIGIBLE',commercial_recommendation_allowed=False,**SAFETY)


def legacy_adapter(row, *, as_of):
    """Existing Phase 4.1 output has no authenticated eligibility classification.
    Never translate a legacy launch engine into an asserted private-label strategy.
    """
    from phase41_recommendations import safe, key
    safe(row); ident=row['identity']; key(ident)
    target=ident['design_id'] if ident['engine']=='FBA_LAUNCH' else ident['reference_asin']
    return dict(legacy_identity=dict(ident),legacy_decision=row['decision'],product_id=target,
                strategy_candidates=list(('GENERIC','PRIVATE_LABEL') if ident['engine']=='FBA_LAUNCH' else ('BRANDED_RESELLING',)),
                status='WITHHELD',eligibility=eligibility(ident['market'],target,[],as_of=as_of),**SAFETY)


def report():
    from phase40a_orchestration import MARKETS as legacy_markets, route
    from phase41_recommendations import report as legacy_report
    as_of='2026-12-10'
    legacy=legacy_report()
    adapted=[legacy_adapter(r,as_of=as_of) for r in legacy['rows']]
    examples=[]
    for cat, ingestion in [('KITCHEN_UTENSIL',False),('PET_FOOD',True),('UNKNOWN',None)]:
        for market in ('UK','IE','US'):
            for strategy in STRATEGIES:
                for method in METHODS:
                    ev=dict(market=market,product_id='FIX-PRODUCT',category=cat,intended_ingestion=ingestion,kind='SYNTHETIC',source='fixture:phase43a',observed_on=as_of)
                    examples.append(gate(market,strategy,method,'FIX-PRODUCT',[ev],stage='DISCOVERY',as_of=as_of))
    routes=[route(m,e) for m in legacy_markets for e in ('RESELLING','FBA_LAUNCH')]
    return dict(phase='4.3A',mode='SYNTHETIC_OFFLINE_ONLY',business=business(),markets=[market_config(m) for m in MARKETS],strategies=list(STRATEGIES),methods=list(METHODS),outcomes=list(OUTCOMES),stages=list(STAGES),example_counts=dict(Counter(x['status'] for x in examples)),examples=examples,legacy_counts=legacy['counts'],legacy_withheld=len(adapted),legacy_rows=adapted,legacy_routes=[dict(market=r['market'],currency=r['currency'],engine=r['engine'],status=r['status']) for r in routes],remaining_gates=['CLASSIFICATION_PROVIDER_AND_AUTHENTICATION','CENTRAL_GATE_INTEGRATION_INTO_ALL_LIVE_PATHS','MARKET_CONFIG_SOURCE_VERIFICATION','STRATEGY_COMPARISON','REGULATORY_VERIFICATION'],**SAFETY)


if __name__=='__main__':
    print(json.dumps(report(),indent=2,allow_nan=False))
