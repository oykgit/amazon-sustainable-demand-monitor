"""One public UK catalogue fetch per eligible run; no identifiers sent to supplier.
Catalogue leads, not verified quotes or purchase instructions. No raw-data persistence.
"""
import csv
import io
import re
import time
import zipfile
import urllib.request
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_CEILING
from datetime import datetime, timezone
from expanded_wholesale_feed import download, header, MAX_ROWS, MAX_BYTES, allowed, Redirect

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

def assortment_kind(v):
    v=v.strip().casefold()
    if v=='1':return 'ONE_UNVERIFIED'
    if v in ('n','no','false','0'):return 'NO'
    if v in ('y','yes','true') or (v.isascii() and v.isdigit() and int(v)>1):return 'MULTIPLE_OR_YES'
    return 'UNKNOWN'

def flag(v):
    v=v.strip().casefold()
    return 'NO' if v in ('n','no','false','0') else ('YES' if v in ('y','yes','true','1') else 'UNKNOWN')

XLSX_FEED="https://dl.dropbox.com/s/a030cu4yrlq021d/TradeStockFull.xlsx?dl=1"

def download_xlsx():
    if not allowed(XLSX_FEED):raise ValueError("FEED_SCOPE")
    deadline=time.monotonic()+35
    req=urllib.request.Request(XLSX_FEED,headers={"User-Agent":"AmazonMonitor/1.0 supplier feed","Accept":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/octet-stream"})
    with urllib.request.build_opener(Redirect()).open(req,timeout=10) as resp:
        if resp.status!=200 or not allowed(resp.geturl()):raise ValueError("FEED_RESPONSE")
        raw=bytearray()
        while True:
            if time.monotonic()>deadline:raise ValueError("FEED_DEADLINE")
            chunk=resp.read(65536)
            if not chunk:break
            raw.extend(chunk)
            if len(raw)>MAX_BYTES:raise ValueError("FEED_SIZE")
    return bytes(raw)

def text_cell(v):
    if v is None:return ""
    if isinstance(v,str):return v
    if type(v) is bool:return "true" if v else "false"
    if type(v) in (int,float):
        d=Decimal(str(v))
        if not d.is_finite():return ""
        return format(d.normalize(),"f")
    return ""

def xlsx_rows(raw):
    # No extraction to disk; no macros or external links; check expanded size
    # before loading a publicly supplied workbook.
    from openpyxl import load_workbook
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members=archive.infolist()
        if len(members)>200 or sum(x.file_size for x in members)>120*1024*1024 or any(x.file_size>60*1024*1024 for x in members):raise ValueError("ZIP_SCOPE")
        if any("vbaProject" in x.filename or "externalLinks/" in x.filename for x in members):raise ValueError("ZIP_SCOPE")
    wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True,keep_links=False)
    try:
        if len(wb.worksheets)!=1:raise ValueError("WORKBOOK_SHEET_SCOPE")
        sheet=wb.worksheets[0]
        if (sheet.max_row or 0)>MAX_ROWS+1 or (sheet.max_column or 0)>33:raise ValueError("WORKBOOK_DIMENSIONS")
        rows=sheet.iter_rows(min_col=1,max_col=33,values_only=True)
        headers=tuple(text_cell(v).strip() for v in next(rows))
        if headers[:32]!=EXPECTED[:32]:
            print("SUPPLIER_WORKBOOK_HEADER_MATCHES",sum(a==b for a,b in zip(headers[:32],EXPECTED[:32])))
            raise ValueError("EXACT_CONTRACT_CHANGED")
        for row in rows:
            yield [text_cell(v) for v in row]
    finally:wb.close()

def parse(raw):
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:raise ValueError('FEED_SIZE')
    reader=xlsx_rows(raw)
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
        item=row['Item No'].strip(); discontinued=flag(row['Discontinued']); assortment=assortment_kind(row['Assortment'])
        counts['discontinued_'+discontinued]+=1;counts['assortment_'+assortment]+=1
        if code:counts['valid_barcode']+=1
        if price is not None:counts['numeric_price']+=1
        if stock is not None:counts['numeric_stock']+=1
        if moq is not None and moq>0:counts['numeric_moq']+=1
        if code:
            # Keep ambiguous/invalid rows in the index so duplicates cannot be ignored.
            valid=(price is not None and stock is not None and moq is not None and moq>0 and stock>=moq
                   and discontinued=='NO' and bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,39}',item)))
            index[code].append((item,price,stock,moq,assortment) if valid else None)
            if valid:counts['eligible_rows']+=1
    if not counts['rows'] or not counts['valid_barcode'] or not counts['numeric_price']:raise ValueError('EMPTY_OR_INVALID_FEED')
    counts['duplicate_barcodes']=sum(len(v)>1 for v in index.values())
    return index,dict(counts)

def ceil(v):return int(Decimal(v).to_integral_value(rounding=ROUND_CEILING))

def match(code,fee,index):
    found=index.get(code,[])
    if not found:return {'status':'NO_EXACT_CATALOGUE_MATCH'}
    if len(found)!=1 or found[0] is None:return {'status':'CATALOGUE_MATCH_HELD'}
    item,price,stock,moq,assortment=found[0]
    result=dict(status='EXACT_GTIN_CATALOGUE_LEAD',supplier_item=item,price_pence=price,stock=stock,moq=moq,assortment=assortment)
    if assortment not in ('NO','ONE_UNVERIFIED') or not isinstance(fee,dict) or fee.get('status')!='INDICATIVE_FEE_SCENARIO':return result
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

def assess_batch(candidates,previews,deadline,fetch=download_xlsx):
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
        _,stats=parse(download_xlsx())
        print('SUPPLIER_FULL_CATALOGUE_CONTRACT_VERIFIED',stats)
    except Exception as exc:
        known={'FEED_SIZE','EXACT_CONTRACT_CHANGED','ROW_LIMIT','ROW_WIDTH','EMPTY_OR_INVALID_FEED','ZIP_SCOPE','WORKBOOK_SHEET_SCOPE','WORKBOOK_DIMENSIONS','FEED_DEADLINE'}
        print('SUPPLIER_FULL_CATALOGUE_UNCONFIRMED',str(exc) if type(exc) is ValueError and str(exc) in known else type(exc).__name__)
        raise SystemExit(1)
