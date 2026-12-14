"""Offline financial model. No live tax, fee, FX or purchasing authorization."""
import argparse, datetime as dt, hashlib, json
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from pathlib import Path
from phase50c_history import build as history_build
D=Decimal
COSTS=('goods','freight','duty','prep','fulfilment','storage','advertising','returns','other')
POLICY=dict(minimum_profit_eur='2',minimum_roi='0.20',minimum_margin='0.10',reserve='0.20',max_quote_age_days=7)
def dec(v, upper='1000000'):
    if type(v) not in (str,int): raise ValueError('Decimal string or integer required')
    try: x=D(v)
    except Exception as e: raise ValueError('Invalid decimal') from e
    if not x.is_finite() or not 0<=x<=D(upper): raise ValueError('Out of range')
    return x

def money(x): return str(x.quantize(D('.01'),rounding=ROUND_HALF_UP))
def ratio(x): return str(x.quantize(D('.0001'),rounding=ROUND_HALF_UP))
def assess(p,q,as_of):
    out=dict(asin=p['asin'],title=p['title'],history_status=p['status'],evidence_kind='SIMULATED',metrics=None,missing=[],reasons=[],verified_opportunity=False)
    if p['status']!='SIMULATED_HISTORY_SCREEN_PASSED':
        out['status']='WITHHELD_HISTORY'; return out
    required={'evidence_kind','currency','quote_date','gross_price','sales_vat_rate','referral_rate_on_gross','fx_eur_per_gbp','quantity','costs_ex_vat','input_vat_paid_per_unit','input_vat_recoverable_per_unit','setup_cost_ex_vat','setup_vat_paid','setup_vat_recoverable','tax_treatment'}
    if q is None: q={}
    if not isinstance(q,dict): raise ValueError('Invalid quote')
    if q and (q.get('evidence_kind')!='SIMULATED' or q.get('currency')!='GBP'): raise ValueError('Only simulated GBP quotes')
    missing=required-set(q)|{k for k in required if q.get(k) is None}
    if missing:
        out.update(status='PENDING_EVIDENCE',missing=sorted(missing)); return out
    if q['tax_treatment']!='SELLER_REMITTANCE_SCENARIO':
        out.update(status='PENDING_EVIDENCE',missing=['Supported VAT treatment']); return out
    age=(dt.date.fromisoformat(as_of)-dt.date.fromisoformat(q['quote_date'])).days
    if age<0: raise ValueError('Future quote')
    if age>POLICY['max_quote_age_days']:
        out.update(status='PENDING_EVIDENCE',missing=['Fresh financial quote']); return out
    costs=q['costs_ex_vat']
    if not isinstance(costs,dict) or set(costs)-set(COSTS): raise ValueError('Invalid cost categories')
    if any(costs.get(k) is None for k in COSTS):
        out.update(status='PENDING_EVIDENCE',missing=['cost:'+k for k in COSTS if costs.get(k) is None]); return out
    costs={k:dec(v) for k,v in costs.items()}; n=q['quantity']
    if type(n) is not int or not 1<=n<=100000: raise ValueError('Invalid quantity')
    gross=dec(q['gross_price']); vat=dec(q['sales_vat_rate'],'1'); referral=dec(q['referral_rate_on_gross'],'1'); fx=dec(q['fx_eur_per_gbp'],'10')
    paid=dec(q['input_vat_paid_per_unit']); recover=dec(q['input_vat_recoverable_per_unit']); setup=dec(q['setup_cost_ex_vat']); sp=dec(q['setup_vat_paid']); sr=dec(q['setup_vat_recoverable'])
    if not gross or not fx or recover>paid or sr>sp: raise ValueError('Invalid price, FX or VAT recovery')
    fixed=sum(costs.values())+paid-recover+(setup+sp-sr)/n
    coefficient=1/(1+vat)-referral
    if coefficient<=0 or fixed<=0: raise ValueError('Invalid cost or revenue model')
    def scenario(price, rate, cost_factor):
        net=price/(1+vat); fee=price*referral; total=fixed*cost_factor+fee; profit=net-total
        return dict(net_revenue_eur=money(net*rate),unit_cost_eur=money(total*rate),unit_profit_eur=money(profit*rate),roi=ratio(profit/total),margin=ratio(profit/net)),profit*rate,profit/total,profit/net
    base,profit,roi,margin=scenario(gross,fx,D(1))
    # Conservative cash envelope includes all modeled costs, even sale-contingent ones, before recoveries.
    cash=(sum(costs.values())+paid+gross*referral)*n+setup+sp
    cash_eur=cash*fx
    affordable={str(b):cash_eur<=D(b)*(1-D(POLICY['reserve'])) for b in (500,1000)}
    stress,stress_profit,_,_=scenario(gross*D('.9'),fx*D('.95'),D('1.1'))
    base.update(gross_price_gbp=money(gross),output_vat_gbp=money(gross-gross/(1+vat)),referral_fee_gbp=money(gross*referral),costs_ex_vat_gbp={k:money(v) for k,v in costs.items()},input_vat_unrecoverable_gbp=money(paid-recover),setup_allocated_gbp=money((setup+sp-sr)/n),fx_eur_per_gbp=str(fx),quantity=n,cash_envelope_eur=str(cash_eur.quantize(D('.01'),rounding=ROUND_CEILING)),affordable=affordable,break_even_gross_gbp=str((fixed/coefficient).quantize(D('.01'),rounding=ROUND_CEILING)),stress=stress,stress_assumptions='Price -10%, GBP/EUR -5%, fixed unit costs +10%')
    if profit<D(POLICY['minimum_profit_eur']): out['reasons'].append('Minimum profit')
    if roi<D(POLICY['minimum_roi']): out['reasons'].append('Minimum ROI')
    if margin<D(POLICY['minimum_margin']): out['reasons'].append('Minimum margin')
    if not any(affordable.values()): out['reasons'].append('Capital limit')
    if stress_profit<=0: out['reasons'].append('Stress loss or break-even')
    out.update(metrics=base,status='SIMULATED_FINANCIAL_REJECTED' if out['reasons'] else 'SIMULATED_FINANCIAL_SCREEN_PASSED'); return out

def build(feed,history,finance):
    h=history_build(feed,history)
    if finance.get('schema')!='phase50d-finance-v1' or finance.get('mode')!='SYNTHETIC_OFFLINE_ONLY' or finance.get('marketplace')!='Amazon UK' or finance.get('as_of')!=h['as_of']: raise ValueError('Invalid finance contract')
    quotes=finance['products']; ids={p['asin'] for p in h['products']}
    if not isinstance(quotes,dict) or not set(quotes)<=ids: raise ValueError('Unknown quote identity')
    rows=[assess(p,quotes.get(p['asin']),h['as_of']) for p in h['products']]
    return dict(phase='5.0D',status='OFFLINE_FINANCE_READY',mode='SYNTHETIC_OFFLINE_ONLY',marketplace='Amazon UK',as_of=h['as_of'],policy=POLICY,products=rows,counts={s:sum(p['status']==s for p in rows) for s in ('WITHHELD_HISTORY','PENDING_EVIDENCE','SIMULATED_FINANCIAL_REJECTED','SIMULATED_FINANCIAL_SCREEN_PASSED')},network_requests=0,paid_calls=0,database_writes=0,emails_sent=0,orders_placed=0,verified_live_opportunities=0,live_authorized=False,purchases_enabled=False,commercial_reporting_enabled=False,production_ready=False,remaining_gates=['VERIFIED_VAT_TREATMENT','AUTHORIZED_FEE_AND_FX_EVIDENCE','CUSTOMS_AND_LANDED_COST_VALIDATION','LIVE_HISTORY_PROVIDER','DURABLE_STORAGE','SCHEDULER_COMMISSIONING'])
def main():
    p=argparse.ArgumentParser(); p.add_argument('--feed',type=Path,default=Path('fixtures/phase50b/feed.json')); p.add_argument('--history',type=Path,default=Path('fixtures/phase50c/history.json')); p.add_argument('--finance',type=Path,default=Path('fixtures/phase50d/finance.json')); p.add_argument('--output',type=Path,required=True); a=p.parse_args()
    r=build(a.feed,json.loads(a.history.read_bytes()),json.loads(a.finance.read_bytes())); r['input_sha256']={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in [('feed',a.feed),('history',a.history),('finance',a.finance)]}; a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(r,indent=2)+'\n'); print(r['status'])
if __name__=='__main__': main()
