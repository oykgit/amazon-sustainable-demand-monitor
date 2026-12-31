"""One public UK catalogue fetch per eligible run; no identifiers sent to supplier.
Catalogue leads, not verified quotes or purchase instructions. No raw-data persistence.
"""
import csv
import io
import re
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_CEILING
from datetime import datetime, timezone
from expanded_wholesale_feed import download, header, MAX_ROWS, MAX_BYTES

EXPECTED=('Item No','Stock Level','Item Name','Price','Break1','Break1Price','Break2','Break2Price','Barcode','Material','Min Order Qty','Assortment','Height','Width','Depth','Individual Weight','Inner','Outer','Commodity Code','Country of Origin','Packing Info','RRP','Pack Height','Pack Width','Pack Depth','Packed Weight','First Delivery','Last Delivery','Discontinued','URL Links','Description','Colour','__IGNORED_COLUMN_33__')
PROVIDER='SOMETHING_DIFFERENT_WHOLESALE'

# Explicit scenario, not an FX quote, tax determination or checkout quotation.
EUR_PER_GBP=Decimal('1.25')

def gtin(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{8}|[0-9]{12,14}',value):return None
    if not value.strip('0'):return None
    if sum(int(c)*(3 if i%2==0 else 1) for i,c in enumerate(reversed(value[:-1])))%10 != (-int(value[-1]))%10:return None
    return value.zfill(14)

def identity(p):
    if not isinstance(p,dict):return None
    if type(p.get('packageQuantity')) is not int or p['packageQuantity']!=1:return None
    if type(p.get('numberOfItems')) is not int or p['numberOfItems']!=1:return None
    if p.get('bundleItems'):return None
    ids=set()
    for key in ('eanList','upcList','gtinList'):
        v=p.get(key)
        if v is None:continue
        if not isinstance(v,list) or len(v)>20:return None
        for x in v:
            y=gtin(x)
            if not y:return None
            ids.add(y)
    return next(iter(ids)) if len(ids)==1 else None

def number(v,hi):
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,7}',v.strip()):
        n=int(v)
        if 0<=n<=hi:return n
    return None

def money(v):
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,2})?',v.strip()):
        n=int(Decimal(v)*100)
        if 1<=n<=100000:return n
    return None

def flag(v):
    v=v.strip().casefold()
    return 'NO' if v in ('n','no','false','0') else ('YES' if v in ('y','yes','true','1') else 'UNKNOWN')

def parse(raw):
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:raise ValueError('FEED_SIZE')
    cols,sep=header(raw)
    if tuple(cols)!=EXPECTED or sep!='\t':raise ValueError('EXACT_CONTRACT_CHANGED')
    encoding='utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
    reader=csv.reader(io.StringIO(raw.decode(encoding),newline=''),delimiter=sep,strict=True)
    next(reader)
    index=defaultdict(list);counts=Counter()
    for fields in reader:
        if not fields or not any(fields):continue
        counts['rows']+=1
        if counts['rows']>MAX_ROWS:raise ValueError('ROW_LIMIT')
        # The ignored final header may have no corresponding trailing cell.
        if len(fields)==len(EXPECTED)-1:fields.append('')
        if len(fields)!=len(EXPECTED):
            print('SUPPLIER_ROW_WIDTH',len(fields))
            raise ValueError('ROW_WIDTH')
        row=dict(zip(EXPECTED,fields))
        code=gtin(row['Barcode'].strip()); price=money(row['Price']); stock=number(row['Stock Level'],1000000);moq=number(row['Min Order Qty'],10000)
        item=row['Item No'].strip(); discontinued=flag(row['Discontinued']); assortment=flag(row['Assortment'])
        counts['discontinued_'+discontinued]+=1;counts['assortment_'+assortment]+=1
        if code:counts['valid_barcode']+=1
        if price is not None:counts['numeric_price']+=1
        if stock is not None:counts['numeric_stock']+=1
        if moq is not None and moq>0:counts['numeric_moq']+=1
        if code:
            # Keep ambiguous/invalid rows in the index so duplicates cannot be ignored.
            valid=(price is not None and stock is not None and moq is not None and moq>0 and stock>=moq
                   and discontinued=='NO' and assortment=='NO' and bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,39}',item)))
            index[code].append((item,price,stock,moq) if valid else None)
            if valid:counts['eligible_rows']+=1
    if not counts['rows'] or not counts['valid_barcode'] or not counts['numeric_price']:raise ValueError('EMPTY_OR_INVALID_FEED')
    counts['duplicate_barcodes']=sum(len(v)>1 for v in index.values())
    return index,dict(counts)

def ceil(v):return int(Decimal(v).to_integral_value(rounding=ROUND_CEILING))

def match(code,fee,index):
    found=index.get(code,[])
    if not found:return {'status':'NO_EXACT_CATALOGUE_MATCH'}
    if len(found)!=1 or found[0] is None:return {'status':'CATALOGUE_MATCH_HELD'}
    item,price,stock,moq=found[0]
    result=dict(status='EXACT_GTIN_CATALOGUE_LEAD',supplier_item=item,price_pence=price,stock=stock,moq=moq)
    if not isinstance(fee,dict) or fee.get('status')!='INDICATIVE_FEE_SCENARIO':return result
    # Compare MOQ and small trial batches, never assumed volume discounts.
    # UK-mainland supplier delivery, 20% acquisition VAT cash stress scenario,
    # plus illustrative £1/unit prep/inbound reserve. Not actual landed cost.
    options=[]
    for qty in sorted({moq, max(moq,((10+moq-1)//moq)*moq),max(moq,((25+moq-1)//moq)*moq)}):
        if qty>stock or qty>1000:continue
        goods=price*qty
        ship=0 if goods>=7500 else (795 if goods>=5000 else 1295)
        cash=ceil(Decimal(goods+ship)*Decimal('1.20'))+100*qty
        landed=ceil(Decimal(cash)/qty)
        net=fee['sale_pence']-fee['vat_scenario_pence']-fee['referral_pence']-fee['fulfilment_pence']-fee['extra_reserve_pence']-landed
        roi=net*10000//landed
        eur=ceil(Decimal(cash)*EUR_PER_GBP)
        options.append(dict(quantity=qty,delivery_pence=ship,capital_gbp_pence=cash,capital_eur_cents=eur,landed_pence=landed,net_pence=net,roi_basis_points=roi))
    affordable=[x for x in options if x['capital_eur_cents']<=100000]
    if affordable:
        # Prefer better unit contribution, then smaller cash outlay; no purchase advice.
        scenario=max(affordable,key=lambda x:(x['net_pence'],-x['capital_eur_cents']))
        result.update(status='INDICATIVE_RESELLING_SCENARIO',**scenario)
    return result

def assess_batch(candidates,previews,deadline,fetch=download):
    # Aligned list of results; no identity stored for rejected demand screens.
    results=[None]*len(candidates)
    for i,c in enumerate(candidates):
        if c=="HOLD":results[i]={"status":"PRODUCT_IDENTIFIER_OR_PACK_HOLD"}
    eligible=[i for i,c in enumerate(candidates) if c not in (None,"HOLD")]
    if not eligible:return results
    try:
        if (deadline-datetime.now(timezone.utc)).total_seconds()<90:raise ValueError('DEADLINE_BUFFER')
        index,_=parse(fetch())
    except Exception:
        for i in eligible:results[i]={'status':'SUPPLIER_FEED_UNAVAILABLE'}
        return results
    for i in eligible:results[i]=match(candidates[i],previews[i],index)
    return results

if __name__=='__main__':
    try:
        _,stats=parse(download())
        print('SUPPLIER_FULL_CATALOGUE_CONTRACT_VERIFIED',stats)
    except Exception as exc:
        known={'FEED_SIZE','EXACT_CONTRACT_CHANGED','ROW_LIMIT','ROW_WIDTH','EMPTY_OR_INVALID_FEED'}
        print('SUPPLIER_FULL_CATALOGUE_UNCONFIRMED',str(exc) if type(exc) is ValueError and str(exc) in known else type(exc).__name__)
        raise SystemExit(1)
