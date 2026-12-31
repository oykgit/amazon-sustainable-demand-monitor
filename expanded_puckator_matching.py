"""One authorized catalogue fetch, private exact GTIN leads only.
The observed UK JSON contract has textual sku/barcode/stocklevel/price/qtyincrement.
Order increment is not a verified MOQ, pack identity or delivered cost.
"""
import json
import re
from collections import defaultdict, Counter
from datetime import datetime, timezone
from expanded_puckator_feed import MAX_BYTES, MAX_ROWS, unique_object, reject_constant, normalized_key
from expanded_supplier_matching import gtin, money, number

FIELDS={"sku","barcode","stocklevel","price","qtyincrement"}

def index_json(raw):
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:raise ValueError("FEED_SIZE")
    rows=json.loads(raw,object_pairs_hook=unique_object,parse_constant=reject_constant)
    if type(rows) is not list or not rows or len(rows)>MAX_ROWS:raise ValueError("ROW_CONTRACT")
    idx=defaultdict(list);counts=Counter()
    for row in rows:
        if type(row) is not dict:raise ValueError("ROW_CONTRACT")
        groups=defaultdict(list)
        for k,v in row.items():
            n=normalized_key(k)
            if n in FIELDS:groups[n].append(v)
        # Keep all valid barcodes in ambiguous rows, so a valid duplicate cannot
        # bypass a collision or malformed stock/price/increment.
        barcodes={gtin(x.strip()) for x in groups["barcode"] if isinstance(x,str)}-{None}
        counts["rows"]+=1
        if not barcodes:continue
        valid=all(len(groups[k])==1 and type(groups[k][0]) is str for k in FIELDS)
        entry=None
        if valid:
            item=groups["sku"][0].strip()
            stock=number(groups["stocklevel"][0],1000000)
            price=money(groups["price"][0])
            increment=number(groups["qtyincrement"][0],10000)
            if (price is not None and stock is not None and increment is not None
                and 0<increment<=stock and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}",item)):
                entry=(item,price,stock,increment)
        for code in barcodes:idx[code].append(entry)
        counts["eligible_rows"]+=int(entry is not None)
    if not idx or not counts["eligible_rows"]:raise ValueError("EMPTY_OR_INVALID_FEED")
    counts["duplicate_barcodes"]=sum(len(v)>1 for v in idx.values())
    return idx,dict(counts)

def match(code,index):
    found=index.get(code,[])
    if not found:return {"status":"NO_EXACT_CATALOGUE_MATCH"}
    if len(found)!=1 or found[0] is None:return {"status":"CATALOGUE_MATCH_HELD"}
    item,price,stock,increment=found[0]
    return dict(status="EXACT_GTIN_CATALOGUE_LEAD",supplier_item=item,price_pence=price,
                stock=stock,order_increment=increment)

def assess_batch(candidates,deadline,fetch):
    results=[None]*len(candidates)
    eligible=[]
    for i,c in enumerate(candidates):
        if c=="HOLD":results[i]={"status":"PRODUCT_IDENTIFIER_OR_PACK_HOLD"}
        elif c is not None:eligible.append(i)
    if not eligible:return results
    try:
        # Up to two bounded HTTPS requests; reserve time for settlement.
        if (deadline-datetime.now(timezone.utc)).total_seconds()<120:raise ValueError("DEADLINE_BUFFER")
        idx,_=index_json(fetch())
    except Exception:
        for i in eligible:results[i]={"status":"SUPPLIER_FEED_UNAVAILABLE"}
        return results
    for i in eligible:results[i]=match(candidates[i],idx)
    return results
