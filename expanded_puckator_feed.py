"""Account-authorized UK feed diagnostic. No raw feed persistence or secret logging.
Only a catalogue lead; pack identity and actual landed cost remain unverified.
"""
import csv
import io
import json
import os
import re
import time
import urllib.request
from collections import Counter, defaultdict
from decimal import Decimal
from expanded_supplier_matching import gtin, money, number

REQUIRED = {"Product Code", "EAN", "Stock Level", "Price", "Enforced"}
MAX_BYTES = 24 * 1024 * 1024
MAX_ROWS = 100000

# Documented on the authenticated Puckator Feeds page, 2026-12-31.
AUTH_URL = "https://www.puckator.co.uk/rest/all/V1/integration/customer/token"
PRODUCT_URL = "https://www.puckator.co.uk/rest/puck_gb/V1/customer/feed/products"
APPROVAL = "AUTHORIZE_ONE_PUCKATOR_READ_ONLY_DIAGNOSTIC"

def allowed(url):
    # Credentials must never be sent to a different host, path, or redirect.
    return url == PRODUCT_URL

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("REDIRECT_HELD")

def request_json(url, *, method, headers, data=None, limit=MAX_BYTES):
    if (method,url) not in {("POST",AUTH_URL),("GET",PRODUCT_URL)}:
        raise ValueError("ENDPOINT_SCOPE")
    deadline = time.monotonic() + 45
    req = urllib.request.Request(url,method=method,headers={"Accept":"application/json","User-Agent":"AmazonMonitor/1.0",**headers},data=data)
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=15) as resp:
        if resp.status!=200 or resp.geturl()!=url:
            raise ValueError("RESPONSE_SCOPE")
        if resp.headers.get_content_type()!="application/json":
            raise ValueError("NON_JSON_RESPONSE")
        raw=bytearray()
        while True:
            if time.monotonic()>deadline:raise ValueError("FEED_DEADLINE")
            chunk=resp.read(65536)
            if not chunk:break
            raw.extend(chunk)
            if len(raw)>limit:raise ValueError("RESPONSE_SIZE")
    return bytes(raw)

def token_for(username,password,request=request_json):
    if not isinstance(username,str) or not isinstance(password,str) or not username or not password:
        raise ValueError("CREDENTIALS_MISSING")
    if len(username)>320 or len(password)>2048:
        raise ValueError("CREDENTIALS_INVALID")
    payload=json.dumps({"username":username,"password":password}).encode("utf-8")
    raw=request(AUTH_URL,method="POST",headers={"Content-Type":"application/json"},data=payload,limit=16384)
    token=json.loads(raw)
    if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9._~+/-]{16,2048}={0,2}",token):
        raise ValueError("TOKEN_CONTRACT_UNCONFIRMED")
    return token

def download(url,username,password,request=request_json):
    if not allowed(url):raise ValueError("FEED_URL_SCOPE")
    # New token at the start of each authorized run. No stored bearer token,
    # retry, background credential refresh, or order/other account operations.
    token=token_for(username,password,request)
    return request(url,method="GET",headers={"Authorization":"Bearer "+token})

def unique_object(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("DUPLICATE_JSON_KEY")
        out[k]=v
    return out

def reject_constant(_):
    raise ValueError("NONFINITE_JSON")

# Only known field labels/structural keys may be reported; no raw supplier
# content, arbitrary keys, example values or secrets in workflow output.
SAFE_KEYS=frozenset({"items","products","data","result","results","feed","product","rows",
    "productcode","productmodel","model","sku","itemno","name","stocklevel","stock","qty",
    "duedate","ean","eanbarcode","barcode","description","dimensions","price","enforced",
    "quantityincrement","minorderqty","minimumquantity","weight","weightkg","tieredpricing",
    "imagefilename","brand","rrp","extrainner","inner","cartonquantity","categories",
    "attributes","attribute","value","code","customattributes","totalcount"})
QUANTITY_FIELDS=frozenset({
    "enforced","enforcedqty","enforcedquantity","quantityenforced","qtyincrement","qtyincrements",
    "qtyinc","qtyincr","quantityincrement","quantityincrements","orderincrement","orderqtyincrement",
    "orderquantityincrement","purchaseincrement","purchaseqtyincrement","minorderqty","minorderquantity",
    "minimumorderqty","minimumorderquantity","minimumquantity","minqty","minquantity",
    "minsaleqty","minsalequantity","minimumsalequantity","minpurchaseqty","minpurchasequantity",
    "minimumpurchasequantity","minimumpurchaseqty","minimumorder","minorder","orderquantity",
    "orderqty","quantity","qty","packqty","packquantity","packsize","qtyperpack","qtyperunit",
    "piecesperpack","unitsperpack","sellingunit","salesunit","unitqty","step","increment",
    "qtyperinner","innerqty","inner","extrainner","cartonquantity","cartonqty"
})
SAFE_KEYS=SAFE_KEYS|QUANTITY_FIELDS

def normalized_key(key):
    return re.sub(r"[^a-z0-9]","",key.lower())

def numeric_text(value):
    # Decimal preserves JSON numbers exactly. Never interpret boolean, exponent
    # or unverified locale separators as prices or quantities.
    if type(value) is str:return value.strip()
    if type(value) is int:return str(value)
    if type(value) is Decimal and value.is_finite():return str(value)
    return ""

def contract_summary(rows):
    # Only aggregate counts, for fixed labels. Normalized collisions are held.
    fields=defaultdict(Counter)
    collisions=0
    known_barcodes=Counter()
    for row in rows:
        if not isinstance(row,dict):continue
        groups=defaultdict(list)
        for k,v in row.items():
            n=normalized_key(k)
            if n in SAFE_KEYS:groups[n].append(v)
        row_collision=False
        for key,vals in groups.items():
            c=fields[key]
            c["present"]+=1
            if len(vals)!=1:
                c["collision"]+=1
                row_collision=True
                continue
            v=vals[0]
            c["type_"+type(v).__name__]+=1
            if key=="sku":
                if isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}",v.strip()):c["valid_text_sku"]+=1
            elif key=="barcode":
                # Leading zeros cannot be safely reconstructed from numeric data.
                g=gtin(v.strip()) if isinstance(v,str) else None
                if g:
                    c["valid_text_gtin"]+=1
                    known_barcodes[g]+=1
            elif key=="price":
                if money(numeric_text(v)) is not None:c["valid_positive_price"]+=1
            elif key=="stocklevel" or key in QUANTITY_FIELDS:
                n=number(numeric_text(v),1000000)
                if n is not None:c["valid_nonnegative_integer"]+=1
                if n is not None and n>0:c["valid_positive_integer"]+=1
        collisions+=int(row_collision)
    result={k:dict(v) for k,v in sorted(fields.items())}
    return {"field_counts":result,"rows_with_normalized_collision":collisions,
            "unique_valid_text_barcodes":len(known_barcodes),
            "duplicate_valid_text_barcodes":sum(n>1 for n in known_barcodes.values())}

def shape(value):
    if isinstance(value,dict):
        keys={re.sub(r"[^a-z0-9]","",k.lower()) for k in value if isinstance(k,str)}
        return {"type":"object","recognized_keys":sorted(keys&SAFE_KEYS),"unrecognized_keys":len(keys-SAFE_KEYS)}
    if isinstance(value,list):return {"type":"list","length":len(value)}
    return {"type":type(value).__name__}

def diagnose(raw):
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:raise ValueError("FEED_SIZE")
    value=json.loads(raw,object_pairs_hook=unique_object,parse_constant=reject_constant,parse_float=Decimal)
    stats={"root":shape(value)}
    # Accept only structurally bounded lists; this does not establish semantic
    # identities, prices or MOQ. Live schema has not been observed yet.
    if isinstance(value,list):
        rows=value
    elif isinstance(value,dict):
        containers=[(k,v) for k,v in value.items() if isinstance(v,list) and k in {"items","products","data","result","results","feed","rows"}]
        if len(containers)!=1:return stats,False
        key,rows=containers[0]
        stats["container"]=key
    else:return stats,False
    if not rows or len(rows)>MAX_ROWS:return stats,False
    stats["row_count"]=len(rows)
    stats["first_row_shape"]=shape(rows[0])
    stats["object_row_count"]=sum(isinstance(row,dict) for row in rows)
    stats["matching_contract"]=contract_summary(rows)
    # This is descriptive only, not a confirmed live matching contract.
    return stats,stats["object_row_count"]==len(rows)

def parse(raw):
    # Legacy offline CSV fixture parser; not used by the live API diagnostic.
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:
        raise ValueError("FEED_SIZE")
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = [x.strip() for x in next(rows, [])]
    if len(header)!=len(set(header)) or set(header)!=REQUIRED:
        raise ValueError("EXACT_CONTRACT_UNCONFIRMED")
    idx = defaultdict(list)
    counts = Counter()
    for fields in rows:
        counts["rows"] += 1
        if counts["rows"] > MAX_ROWS or len(fields)!=len(header):
            raise ValueError("ROW_CONTRACT")
        row = dict(zip(header, fields))
        code = gtin(row["EAN"].strip())
        if not code:
            counts["invalid_barcode"] += 1
            continue
        price = money(row["Price"])
        stock = number(row["Stock Level"], 1000000)
        moq = number(row["Enforced"], 10000)
        item = row["Product Code"].strip()
        valid = (price is not None and stock is not None and moq is not None and 0 < moq <= stock
                 and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}", item)))
        idx[code].append((item,price,stock,moq) if valid else None)
        counts["eligible_rows" if valid else "held_rows"] += 1
    if not counts["rows"] or not idx or not counts["eligible_rows"]:
        raise ValueError("EMPTY_OR_INVALID_FEED")
    counts["duplicate_barcodes"] = sum(len(v)>1 for v in idx.values())
    return idx, dict(counts)

def match(code, idx):
    rows = idx.get(code, [])
    if not rows:
        return {"status": "NO_EXACT_CATALOGUE_MATCH"}
    if len(rows)!=1 or rows[0] is None:
        return {"status": "CATALOGUE_MATCH_HELD"}
    item, price, stock, moq = rows[0]
    return dict(status="EXACT_GTIN_CATALOGUE_LEAD", supplier="PUCKATOR_UK", supplier_item=item,
                price_pence=price, stock=stock, moq=moq, price_basis="GBP_EX_VAT_FIRST_TIER",
                pack_identity="UNVERIFIED", landed_cost="UNVERIFIED")

def main():
    if os.getenv("PUCKATOR_UK_FEED_ENABLED")!="true" or os.getenv("PUCKATOR_UK_API_APPROVAL")!=APPROVAL:
        print("PUCKATOR_DIAGNOSTIC_DISABLED")
        return 0
    try:
        raw=download(os.getenv("PUCKATOR_UK_FEED_URL",""),os.getenv("PUCKATOR_UK_EMAIL",""),os.getenv("PUCKATOR_UK_PASSWORD",""))
        stats,structured=diagnose(raw)
        print("PUCKATOR_PRIVATE_JSON_SHAPE",json.dumps(stats,sort_keys=True))
        print("PUCKATOR_JSON_SHAPE_READY_REVIEW_REQUIRED" if structured else "PUCKATOR_JSON_SHAPE_UNCONFIRMED_NO_RETRY")
        return 0 if structured else 1
    except Exception:
        # Never log exception strings, raw payloads or credentials.
        print("PUCKATOR_API_DIAGNOSTIC_UNCONFIRMED_NO_RETRY")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
