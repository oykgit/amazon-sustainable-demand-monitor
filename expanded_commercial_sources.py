"""Fixed UK read-only provider requests and bounded enrichment contract.

Requires a separately authorized durable ledger and seller OAuth credentials.
Not invoked by the current campaign. No retry; no purchasing endpoints.
eBay returns retail sourcing leads, NOT wholesale quotes or verified landed cost.
"""
from dataclasses import dataclass,field
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation,ROUND_CEILING
from urllib.parse import urlencode
import base64
import http.client
import json
import re

MARKET="A1F83G8C2ARO7P"
SP="sellingpartnerapi-eu.amazon.com"
EBAY="api.ebay.com"
LWA="api.amazon.com"
OPERATIONS=("amazon_oauth","ebay_oauth","catalog","offers","restrictions","fees","ebay_search")
MAX_BODY=2_000_000

@dataclass(frozen=True)
class Request:
    operation:str
    host:str
    path:str
    method:str
    headers:dict=field(repr=False)
    body:bytes|None=field(default=None,repr=False)

def asin_check(a):
    if not isinstance(a,str) or not re.fullmatch(r"[A-Z0-9]{10}",a):raise ValueError("ASIN")
    return a

def token_check(t):
    if not isinstance(t,str) or not t or len(t)>8192 or any(c in t for c in "\r\n"):
        raise ValueError("TOKEN")
    return t

def gtin_check(g):
    if not isinstance(g,str) or not re.fullmatch(r"(?:[0-9]{8}|[0-9]{12,14})",g):
        raise ValueError("GTIN")
    if len(g)==13 or len(g) in (8,12,14):
        s=sum(int(v)*(3 if i%2==0 else 1) for i,v in enumerate(reversed(g[:-1])))
        if (10-s%10)%10!=int(g[-1]):raise ValueError("GTIN_CHECKSUM")
        return g
    raise ValueError("GTIN")

def oauth_amazon(client_id,secret,refresh):
    return Request("amazon_oauth",LWA,"/auth/o2/token","POST",
        {"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"},
        urlencode({"grant_type":"refresh_token","client_id":token_check(client_id),
                   "client_secret":token_check(secret),"refresh_token":token_check(refresh)}).encode())

def oauth_ebay(client_id,secret):
    b=base64.b64encode((token_check(client_id)+":"+token_check(secret)).encode()).decode()
    return Request("ebay_oauth",EBAY,"/identity/v1/oauth2/token","POST",
        {"Authorization":"Basic "+b,"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"},
        urlencode({"grant_type":"client_credentials","scope":"https://api.ebay.com/oauth/api_scope"}).encode())

def amazon_request(operation,asin,token,*,seller=None,price_pence=None,fba=True):
    asin=asin_check(asin)
    headers={"x-amz-access-token":token_check(token),"Accept":"application/json",
             "User-Agent":"AmazonMonitor/1.0 (Language=Python)"}
    query={}; body=None; method="GET"
    if operation=="catalog":
        path=f"/catalog/2022-04-01/items/{asin}"
        query={"marketplaceIds":MARKET,"includedData":"identifiers"}
    elif operation=="offers":
        path=f"/products/pricing/v0/items/{asin}/offers"
        query={"MarketplaceId":MARKET,"ItemCondition":"New","CustomerType":"Consumer"}
    elif operation=="restrictions":
        path="/listings/2021-08-01/restrictions"
        if not isinstance(seller,str) or not re.fullmatch(r"[A-Z0-9]{1,40}",seller):
            raise ValueError("SELLER")
        query={"asin":asin,"sellerId":seller,"marketplaceIds":MARKET,"conditionType":"new_new"}
    elif operation=="fees":
        if type(price_pence) is not int or not 1<=price_pence<=100000 or type(fba) is not bool:
            raise ValueError("PRICE")
        path=f"/products/fees/v0/items/{asin}/feesEstimate";method="POST"
        headers["Content-Type"]="application/json"
        body=json.dumps({"FeesEstimateRequest":{"MarketplaceId":MARKET,"IsAmazonFulfilled":fba,
             "PriceToEstimateFees":{"ListingPrice":{"CurrencyCode":"GBP","Amount":price_pence/100},
             "Shipping":{"CurrencyCode":"GBP","Amount":0}},
             "Identifier":f"{asin}-{price_pence}-{'FBA' if fba else 'FBM'}"}},separators=(",",":")).encode()
    else: raise ValueError("OPERATION")
    if query:path+="?"+urlencode(query)
    return Request(operation,SP,path,method,headers,body)

def ebay_request(gtin,token):
    q=urlencode({"gtin":gtin_check(gtin),"limit":10,
                 "filter":"buyingOptions:{FIXED_PRICE},conditionIds:{1000}"})
    return Request("ebay_search",EBAY,"/buy/browse/v1/item_summary/search?"+q,"GET",
        {"Authorization":"Bearer "+token_check(token),"X-EBAY-C-MARKETPLACE-ID":"EBAY_GB",
         "Accept":"application/json"})

def allowed(r):
    # No arbitrary request URL, no redirects and no order/listing mutations.
    if not isinstance(r,Request) or r.operation not in OPERATIONS or not isinstance(r.path,str):
        return False
    patterns={
        "amazon_oauth":(LWA,"POST",r"/auth/o2/token"),
        "ebay_oauth":(EBAY,"POST",r"/identity/v1/oauth2/token"),
        "catalog":(SP,"GET",r"/catalog/2022-04-01/items/[A-Z0-9]{10}\?.+"),
        "offers":(SP,"GET",r"/products/pricing/v0/items/[A-Z0-9]{10}/offers\?.+"),
        "restrictions":(SP,"GET",r"/listings/2021-08-01/restrictions\?.+"),
        "fees":(SP,"POST",r"/products/fees/v0/items/[A-Z0-9]{10}/feesEstimate"),
        "ebay_search":(EBAY,"GET",r"/buy/browse/v1/item_summary/search\?.+")}
    h,m,p=patterns[r.operation]
    return (r.host==h and r.method==m and re.fullmatch(p,r.path) is not None
            and not any(c in r.path for c in "\r\n") and len(r.path)<2000)

def exchange(r,*,deadline,permit,settle,validate,connection=http.client.HTTPSConnection):
    """External call only after durable permit. A failed/uncertain call is final.

    The caller must implement a committed shared ledger, not an in-memory flag.
    No production entrypoint or credential-bearing log is provided here.
    """
    if not allowed(r) or not isinstance(deadline,datetime) or deadline.utcoffset() is None:
        raise ValueError("REQUEST_SCOPE")
    if deadline<=datetime.now(timezone.utc):return None
    if permit(r.operation) is not True:return None
    c=None; data=None; accepted=False
    try:
        # A durable reservation may take time. Do not send after expiry.
        remaining=(deadline-datetime.now(timezone.utc)).total_seconds()
        if remaining<=0:raise TimeoutError()
        c=connection(r.host,timeout=min(10,remaining))
        c.request(r.method,r.path,body=r.body,headers=r.headers)
        response=c.getresponse()
        if response.status!=200:raise ValueError("UPSTREAM_STATUS")
        raw=response.read(MAX_BODY+1)
        if len(raw)>MAX_BODY:raise ValueError("BODY_LIMIT")
        payload=json.loads(raw)
        if datetime.now(timezone.utc)>=deadline:raise TimeoutError()
        data=validate(payload)
        if data is None:raise ValueError("VALIDATION")
        accepted=True
    except Exception:
        accepted=False
    finally:
        if c is not None:c.close()
    # Do not retry a transport or settlement that is uncertain.
    if settle(r.operation,accepted) is not True or not accepted:return None
    return data

def oauth_token(body):
    if not isinstance(body,dict) or body.get("token_type","").lower()!="bearer":
        raise ValueError("OAUTH")
    expiry=body.get("expires_in")
    if type(expiry) is not int or not 60<=expiry<=86400:raise ValueError("TOKEN_EXPIRY")
    return token_check(body.get("access_token"))

def catalog_gtins(body,asin):
    if not isinstance(body,dict) or body.get("asin")!=asin_check(asin):raise ValueError("CATALOG_SCOPE")
    result=set()
    for entry in body.get("identifiers",[]):
        if entry.get("marketplaceId")!=MARKET:continue
        for g in entry.get("identifiers",[]):
            if g.get("identifierType") in ("EAN","UPC","GTIN"):
                try:result.add(gtin_check(g.get("identifier")))
                except ValueError:pass
    return sorted(result)

def gbp_pence(m):
    if not isinstance(m,dict) or m.get("CurrencyCode")!="GBP":raise ValueError("CURRENCY")
    v=m.get("Amount")
    if type(v) not in (int,float,str):raise ValueError("PRICE")
    try:n=Decimal(str(v))
    except InvalidOperation:raise ValueError("PRICE")
    if not n.is_finite() or not 0<=n<=1000000:raise ValueError("PRICE")
    return int((n*100).to_integral_value(rounding=ROUND_CEILING))

def fee_summary(body,asin,price_pence,fba=True):
    a=body["payload"]["FeesEstimateResult"]
    i=a["FeesEstimateIdentifier"]
    if (a["Status"]!="Success" or i["MarketplaceId"]!=MARKET or
        i["IdType"]!="ASIN" or i["IdValue"]!=asin_check(asin) or
        i["SellerInputIdentifier"]!=f"{asin}-{price_pence}-{'FBA' if fba else 'FBM'}" or
        gbp_pence(i["PriceToEstimateFees"]["ListingPrice"])!=price_pence):
        raise ValueError("FEES_SCOPE")
    return {"fee_estimate_pence":gbp_pence(a["FeesEstimate"]["TotalFeesEstimate"]),
            "scope":"AMAZON_ESTIMATE_NOT_FULL_COST","confirmed":False}

def offer_summary(body,asin):
    p=body["payload"]
    if p.get("ASIN")!=asin_check(asin) or p.get("MarketplaceID")!=MARKET or p.get("status")!="Success":
        raise ValueError("OFFER_SCOPE")
    offers=p.get("Offers")
    if not isinstance(offers,list) or len(offers)>20:raise ValueError("OFFER_LIST")
    sellers=[]
    for o in offers:
        s=o.get("SellerId")
        if not isinstance(s,str) or not s:raise ValueError("SELLER")
        sellers.append(s)
    return {"observed_lowest_offer_rows":len(offers),"distinct_sellers_in_returned_sample":len(set(sellers)),
            "scope":"LISTING_SAMPLE_NOT_MARKET_SATURATION"}

def restrictions_summary(body):
    rows=body.get("restrictions")
    if not isinstance(rows,list):raise ValueError("RESTRICTIONS")
    if any(not isinstance(x,dict) or x.get("marketplaceId")!=MARKET for x in rows):
        raise ValueError("RESTRICTIONS_SCOPE")
    return {"reported_restrictions":len(rows),"scope":"SELLER_RESTRICTIONS_RESPONSE_NOT_SAFETY_CLEARANCE"}

def ebay_leads(body):
    if not isinstance(body,dict) or body.get("errors"):raise ValueError("EBAY")
    rows=body.get("itemSummaries",[] if body.get("total")==0 else None)
    if not isinstance(rows,list) or len(rows)>10:raise ValueError("EBAY_ROWS")
    prices=[];seen=set()
    for r in rows:
        ident=r.get("itemId")
        if not isinstance(ident,str) or not re.fullmatch(r"v1\|[0-9]+\|[0-9]+",ident) or ident in seen:continue
        seen.add(ident)
        if r.get("conditionId")!="1000" or "FIXED_PRICE" not in r.get("buyingOptions",[]):continue
        p=r.get("price",{})
        try:n=gbp_pence({"CurrencyCode":p.get("currency"),"Amount":p.get("value")})
        except (ValueError,TypeError):continue
        if n>0:prices.append(n)
    return {"retail_lead_count":len(prices),"lowest_asking_price_pence":min(prices) if prices else None,
            "scope":"RETAIL_LEADS_NOT_EXACT_PRODUCT_OR_LANDED_QUOTE","supplier_verified":False}

def collect_one(candidate, env, ledger, deadline, *, transport=exchange):
    """Bounded orchestration: up to 7 read-only API requests, no retry.

    The caller must pass a claimed, durable commercial ledger and a currently
    authorized candidate; integration is deliberately disarmed until that
    policy is installed. Results are in-memory only, with no confirmation.
    """
    required=("COMMERCIAL_AMAZON_CLIENT_ID","COMMERCIAL_AMAZON_CLIENT_SECRET",
              "COMMERCIAL_AMAZON_REFRESH_TOKEN","COMMERCIAL_AMAZON_SELLER_ID",
              "COMMERCIAL_EBAY_CLIENT_ID","COMMERCIAL_EBAY_CLIENT_SECRET")
    if any(not isinstance(env.get(k),str) or not env[k].strip() for k in required):
        return {"status":"SOURCE_CREDENTIALS_REQUIRED","confirmed":False}
    if env.get("COMMERCIAL_SOURCE_APPROVAL")!="AUTHORIZE_ONE_COMMERCIAL_READ_ONLY_REVIEW":
        return {"status":"DISARMED","confirmed":False}
    if candidate.get("status")!="SOURCE_AND_COMMERCIAL_EVIDENCE_REQUIRED":
        return {"status":"CANDIDATE_NOT_ELIGIBLE","confirmed":False}
    asin=asin_check(candidate["asin"])
    raw_price=Decimal(candidate["observed_price_gbp"])*100
    if not raw_price.is_finite() or raw_price!=raw_price.to_integral_value() or not 500<=raw_price<=3000:
        raise ValueError("PRICE")
    price=int(raw_price)
    expiry=datetime.fromisoformat(candidate["expires_at"].replace("Z","+00:00"))
    if expiry.utcoffset() is None or expiry<=datetime.now(timezone.utc):
        return {"status":"CANDIDATE_EXPIRED","confirmed":False}
    deadline=min(deadline,expiry)
    used=0
    def call(req,validator):
        nonlocal used
        if used>=7:raise RuntimeError("SOURCE_BUDGET")
        used+=1
        data=transport(req,deadline=deadline,permit=ledger.permit,settle=ledger.settle,validate=validator)
        if data is None:raise RuntimeError("UNCERTAIN_OR_BLOCKED_NO_RETRY")
        return data
    try:
        # ledger.claim must bind to exact ASIN, scope and deadline, once only.
        if ledger.claim(asin,deadline,7) is not True:
            return {"status":"CLAIM_BLOCKED","confirmed":False}
        at=call(oauth_amazon(*(env[k] for k in required[:3])),oauth_token)
        ids=call(amazon_request("catalog",asin,at),lambda b:catalog_gtins(b,asin))
        offers=call(amazon_request("offers",asin,at),lambda b:offer_summary(b,asin))
        restrictions=call(amazon_request("restrictions",asin,at,seller=env[required[3]]),restrictions_summary)
        fees=call(amazon_request("fees",asin,at,price_pence=price),lambda b:fee_summary(b,asin,price))
        retail=None
        if len({g.zfill(14) for g in ids})==1:
            et=call(oauth_ebay(env[required[4]],env[required[5]]),oauth_token)
            retail=call(ebay_request(max(ids,key=len),et),ebay_leads)
        summary={"offer_rows":offers["observed_lowest_offer_rows"],
                 "seller_count":offers["distinct_sellers_in_returned_sample"],
                 "restrictions":restrictions["reported_restrictions"],
                 "fee_estimate_pence":fees["fee_estimate_pence"],
                 "retail_lead_count":None if retail is None else retail["retail_lead_count"],
                 "retail_minimum_pence":None if retail is None else retail["lowest_asking_price_pence"]}
        if ledger.finish(summary) is not True:raise RuntimeError("SETTLEMENT")
        return {"status":"SOURCE_LEADS_READY_REVIEW_REQUIRED","confirmed":False,
                "offers":offers,"restrictions":restrictions,"fees":fees,"retail":retail,
                "missing":["verified supplier quotation","landed costs","VAT/duty/FX",
                           "safety and IP evidence","strategy-specific product match"],
                "expires_at":deadline.isoformat()}
    except Exception:
        try:ledger.block()
        except Exception:pass
        return {"status":"UNCERTAIN_OR_BLOCKED_NO_RETRY","confirmed":False}
