"""Final UK pilot: capped unattended discovery, private dashboard, operational email.
No orders, supplier quotes, raw provider payload retention or confirmed sales forecasts.
"""
import argparse
import json
import os
import re
import time
from datetime import datetime, timezone
from statistics import median
import stage5o_product_discovery as prior
from stage5d_commissioning import PostgresLedger

APPROVAL="AUTHORIZE_STAGE5P_SEVEN_DAYS_252_TOKENS"
SUCCESS="STAGE5P_PRIVATE_SCREEN_COMPLETE"
PURGED="STAGE5P_RETENTION_CHECKED"
EMAIL_SUCCESS="STAGE5P_EMAIL_ACCEPTED"
# Preserve existing request contract and categories; rotate within provider-returned search results.
REQUIRED={k:v for k,v in prior.REQUIRED.items() if k not in ("STAGE5O_DISCOVERY_ENABLED","STAGE5O_APPROVAL")}
REQUIRED.update(STAGE5O_DISCOVERY_ENABLED="false",STAGE5P_DISCOVERY_ENABLED="true",
                STAGE5P_RETENTION_ENABLED="true",STAGE5P_APPROVAL=APPROVAL)
# Context-sensitive terms: a generic "Home & Kitchen" department is not food contact.
# Explicit risky terms in any title/features or leaf/path beyond the generic department still hold.
FAMILY={
 "cleaning_brush":r"\b(?:cleaning|scrub(?:bing)?)\b.*\bbrush(?:es)?\b|\bbrush(?:es)?\b.*\b(?:cleaning|scrub(?:bing)?)\b",
 "drawer_organiser":r"\bdrawer\b.*\b(?:organi[sz]er|divider)s?\b|\b(?:organi[sz]er|divider)s?\b.*\bdrawer\b",
 "storage_basket":r"\bstorage\b.*\bbaskets?\b|\bbaskets?\b.*\bstorage\b"
}
RISK=prior.RISK
def hold(family,code):
    return dict(family=family,result_code=code,asin=None,months=None,signal_months=None,
                price_pence=None,offer_count=None,cost_ceiling_pence=None)
def identity_code(p,family):
    if not isinstance(p,dict):return "MISSING_PRODUCT"
    if not isinstance(p.get("asin"),str) or not prior.ASIN.fullmatch(p["asin"]) or type(p.get("domainId")) is not int or p["domainId"]!=2 or type(p.get("productType")) is not int or p["productType"]!=0:return "IDENTITY_HOLD"
    if p.get("isAdultProduct") is not False:return "ADULT_STATUS_HOLD"
    if (p.get("isRedirectASIN") is not None and p.get("isRedirectASIN") is not False) or p.get("parentAsin") or p.get("variations"):return "VARIANT_OR_REDIRECT_HOLD"
    if p.get("ingredients") or p.get("isHeatSensitive") is True:return "RISK_HOLD"
    title=p.get("title"); tree=p.get("categoryTree"); features=p.get("features")
    if not isinstance(title,str) or not title.strip() or len(title)>2000 or not isinstance(tree,list) or not tree or len(tree)>30 or not all(isinstance(x,dict) and isinstance(x.get("name"),str) and x["name"].strip() for x in tree):return "METADATA_HOLD"
    if not isinstance(features,list) or not features or len(features)>100 or not all(isinstance(x,str) and x.strip() for x in features):return "METADATA_HOLD"
    # Exact generic department exclusion only, never discard more specific risk labels.
    paths=[x["name"] for x in tree if x["name"].strip().casefold() not in ("home & kitchen","home and kitchen")]
    if not paths:return "METADATA_HOLD"
    if RISK.search(" ".join([title,*features,*paths])):return "RISK_HOLD"
    if not re.search(FAMILY[family],title,re.I):return "FAMILY_HOLD"
    return None

def screen(p,family,now):
    code=identity_code(p,family)
    if code:return hold(family,code)
    return historical_screen(p,family,now)

def historical_screen(p,family,now):
    """Shared historical method; caller MUST first validate identity and safety."""
    # Preserve the 5O historical method, separately from the granular identity assessment.
    try:
        start=now-365*1440
        if not prior.integer(p.get("trackingSince"),0,start) or not prior.integer(p.get("lastUpdate"),now-3*1440,now+5): raise ValueError()
        hist=p["csv"]
        price=prior.pairs(hist[1],now);offers=prior.pairs(hist[11],now)
        refid=p.get("salesRankReference")
        if not prior.integer(refid,1,9223372036854775807): raise ValueError()
        # A category-keyed series is independently comparable even when
        # the product's main rank changed. Never splice rank categories.
        category_series=p.get("salesRanks")
        if isinstance(category_series,dict) and str(refid) in category_series:
            rank=prior.pairs(category_series[str(refid)],now)
        else:
            rank=prior.pairs(hist[3],now)
            ref=prior.pairs(p["salesRankReferenceHistory"],now)
            refs=prior.series(ref,[start,now]+[t for t,v in ref if start<t<=now])
            if not refs or not prior.integer(refs[0],1,9223372036854775807) or len(set(refs))!=1 or refs[0]!=refid: raise ValueError()
        times=[start+720+i*1440 for i in range(365)]
        ranks=prior.series(rank,times);prices=prior.series(price,times)
        months=signal=0; medprices=[]
        # 12 equal-length blocks over the trailing 365 days. Rank improvements are proxies.
        for m in range(12):
            a=m*365//12;b=(m+1)*365//12
            rr=ranks[a:b];pp=prices[a:b]
            if sum(prior.integer(v,1) for v in rr)*10<9*len(rr) or sum(prior.integer(v,1) for v in pp)*10<9*len(pp): continue
            months+=1;medprices.append(int(median([v for v in pp if prior.integer(v,1)])))
            lo=start+a*1440;hi=start+b*1440
            if any(lo<=t<hi and prior.integer(v,1) and prior.integer(prev,1) and v<prev for (_,prev),(t,v) in zip(rank,rank[1:])): signal+=1
        if months!=12 or signal<10: return hold(family,"DEMAND_PROXY_HOLD")
        selling=sorted(medprices)[2]
        count=prior.series(offers,[now])[0]
        if not prior.integer(selling,500,3000) or not prior.integer(count,1,1000): return hold(family,"PRICE_OR_COMPETITION_HOLD")
        # Illustrative all-in selling expense 40% of selling price + £1, target contribution 20%.
        # Not a real fee quote or verified profit.
        ceiling=max(0,(selling*40)//100-100)
        return {"family":family,"result_code":"PRELIMINARY_DEMAND_REVIEW","asin":p["asin"],"months":months,
                "signal_months":signal,"price_pence":selling,"offer_count":count,"cost_ceiling_pence":ceiling}
    except (ValueError,TypeError,KeyError,IndexError,OverflowError): return hold(family,"HISTORY_OR_REFERENCE_HOLD")

class Ledger(PostgresLedger):
    def __init__(self,connect):
        super().__init__(connect);self.day=None
    def claim(self):
        value=self._call("SELECT stage5p.claim()")
        if value is None:return None
        # The claim function returns its date and deadline together.
        self.day=datetime.fromisoformat(value["day"]).date()
        return datetime.fromisoformat(value["deadline"])
    def authorize_send(self,step,cost):return self._call("SELECT stage5p.authorize_send(%s,%s,%s)",(self.day,step,cost)) is True
    def settle(self,step,actual,accepted,reason):return self._call("SELECT stage5p.settle(%s,%s,%s,%s,%s)",(self.day,step,actual,accepted,reason)) is True
    def block(self,reason):return self._call("SELECT stage5p.block(%s)",(self.day,)) is True
    def finish(self,rows):return self._call("SELECT stage5p.finish(%s,%s::jsonb)",(self.day,json.dumps(rows,separators=(",",":")))) is True
    def purge(self):return self._call("SELECT stage5p.purge()")
    def email_claim(self):return self._call("SELECT stage5p.email_claim()")
    def email_settle(self,day,accepted):return self._call("SELECT stage5p.email_settle(%s,%s)",(day,accepted)) is True

def execute(ledger,fetch,now=None):
    """No provider call without committed permit and no retries after uncertainty."""
    try:deadline=ledger.claim()
    except Exception:return "CLAIM_UNCONFIRMED_NO_RETRY"
    if deadline is None:return "CLAIM_BLOCKED"
    step=0;balance=None;chosen={}
    def abort():
        try:ledger.block("SESSION_BLOCKED")
        except Exception:pass
        return "DISCOVERY_BLOCKED_OR_UNCERTAIN_NO_RETRY"
    def call(plan,cost,validator):
        nonlocal step,balance
        if not prior.valid_plan(plan) or step>=4 or (balance is not None and balance<cost):return None
        step+=1;gated=False
        def gate():
            nonlocal gated
            if gated:return False
            gated=ledger.authorize_send(step,cost)
            return gated
        data=fetch(plan,deadline,gate)
        if not gated:return None
        actual=data.get("tokensConsumed") if isinstance(data,dict) else None
        actual=actual if prior.integer(actual) else None
        ok=(isinstance(data,dict) and actual==cost and prior.integer(data.get("tokensLeft")) and not data.get("error") and validator(data))
        if not ledger.settle(step,actual,ok,"ENVELOPE_ACCEPTED" if ok else "RESPONSE_REJECTED") or not ok:return None
        balance=data["tokensLeft"]
        return data
    try:
        # Fixed rotation over returned ordered ASINs, not arbitrary IDs.
        offset=ledger.day.toordinal()*2
        for family in prior.TERMS:
            def check(d):
                a=d.get("asinList")
                return isinstance(a,list) and len(a)<=20 and all(isinstance(v,str) and prior.ASIN.fullmatch(v) for v in a) and len(set(a))==len(a)
            d=call(prior.search_plan(family),10,check)
            if d is None:return abort()
            available=[a for a in d["asinList"] if a not in chosen]
            if available:
                pos=offset%len(available)
                selected=(available[pos:]+available[:pos])[:2]
                chosen.update({a:family for a in selected})
        rows=[]
        if chosen:
            def check(d):
                p=d.get("products")
                return isinstance(p,list) and all(isinstance(v,dict) and isinstance(v.get("asin"),str) and v["asin"] in chosen and type(v.get("domainId")) is int and v["domainId"]==2 for v in p) and len({v["asin"] for v in p})==len(p)
            d=call(prior.batch_plan(list(chosen)),len(chosen),check)
            if d is None:return abort()
            products={p["asin"]:p for p in d["products"]}
            minute=now if now is not None else int((time.time()-prior.EPOCH)//60)
            rows=[screen(products.get(a),f,minute) for a,f in chosen.items()]
        return SUCCESS if ledger.finish(rows) else abort()
    except Exception:return abort()

def connection(env,key="STAGE5D_LEDGER_URL",role="monitor_ingestion"):
    from stage4_service import _connect
    dsn=env.get(key)
    if not dsn:raise ValueError("MISSING_DSN")
    return lambda:_connect(dsn,role)

def run_live(env=None):
    e=os.environ if env is None else env
    if any(e.get(k)!=v for k,v in REQUIRED.items()):return "DISARMED"
    key=e.get("STAGE5D_KEEPA_API_KEY")
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key) or not e.get("STAGE5D_LEDGER_URL"):return "CREDENTIALS_NOT_CONFIGURED"
    try:
        return execute(Ledger(connection(e)),lambda p,d,g:prior.exchange(p,key,d,g))
    except Exception:return "DISCOVERY_BLOCKED_OR_UNCERTAIN_NO_RETRY"

def purge(env=None):
    e=os.environ if env is None else env
    if e.get("STAGE5P_RETENTION_ENABLED")!="true":return "DISARMED"
    try:return PURGED if prior.integer(Ledger(connection(e)).purge()) else "RETENTION_REVIEW_REQUIRED"
    except Exception:return "RETENTION_REVIEW_REQUIRED"

def email_report(payload):
    # Only structured accounting and fresh aggregate counts; no ASIN/title/price or raw data.
    if not isinstance(payload,dict) or set(payload)!={"day","state","requests","known_tokens","unresolved","screened","preliminary","seven_day_runs","seven_day_tokens","seven_day_unresolved"}:raise ValueError("PAYLOAD")
    day=datetime.fromisoformat(payload["day"]).date().isoformat()
    if payload["day"]!=day or payload["state"] not in ("COMPLETE","CLAIMED","BLOCKED","NO_RUN"):raise ValueError("PAYLOAD")
    for k in set(payload)-{"day","state"}:
        if not prior.integer(payload[k],0,28*2147483647):raise ValueError("PAYLOAD")
    if payload["requests"]>4 or payload["screened"]>6 or payload["preliminary"]>payload["screened"] or payload["seven_day_runs"]>7:raise ValueError("PAYLOAD")
    weekly=datetime.fromisoformat(day).weekday()==6
    label="daily + weekly UK research status" if weekly else "daily UK research status"
    if payload["state"] in ("CLAIMED","BLOCKED") or payload["unresolved"]:
        label="research attention required"
    elif payload["preliminary"]:
        label="preliminary demand review available"
    subject=f"Amazon Monitor {label} — {day}"
    body=(f"Private operational summary for {day} UTC\n"
          f"Research state: {payload['state']}\nRequests: {payload['requests']}\n"
          f"Known tokens: {payload['known_tokens']}\nUnresolved or rejected requests: {payload['unresolved']}\n"
          f"Currently visible product screens: {payload['screened']}\nPreliminary demand screens: {payload['preliminary']}\n"
          "Confirmed commercial opportunities: 0 (supplier, fees, tax, safety and IP verification not automated).\n"
          f"Trailing 7 UTC days: {payload['seven_day_runs']} runs; {payload['seven_day_tokens']} known tokens; {payload['seven_day_unresolved']} unresolved or rejected requests.\n"
          "Open your authenticated monitor dashboard for time-limited evidence. Zero visible rows can also mean evidence has expired. "
          "No purchasing instruction. Do not retry an uncertain request or message.")
    return subject,body

def send_daily(ledger,sender,env):
    try:payload=ledger.email_claim()
    except Exception:return "EMAIL_CLAIM_UNCONFIRMED_NO_RETRY"
    if payload is None:return "EMAIL_NOT_CLAIMED"
    try:
        subject,body=email_report(payload)
        r=sender(subject,body,env)
        accepted=isinstance(r,dict) and r.get("accepted") is True and isinstance(r.get("message_id"),str) and bool(r["message_id"].strip())
    except Exception:accepted=False
    try:
        if not ledger.email_settle(payload["day"],accepted):return "EMAIL_SETTLEMENT_UNCONFIRMED_NO_RETRY"
    except Exception:return "EMAIL_SETTLEMENT_UNCONFIRMED_NO_RETRY"
    return EMAIL_SUCCESS if accepted else "EMAIL_UNCONFIRMED_NO_RETRY"

def run_email(env=None):
    e=os.environ if env is None else env
    if e.get("STAGE5P_EMAIL_ENABLED")!="true" or e.get("STAGE5P_RETENTION_ENABLED")!="true":return "DISARMED"
    if not e.get("BREVO_API_KEY") or not e.get("BREVO_SENDER_EMAIL") or e.get("REPORT_RECIPIENT_EMAIL","").strip().casefold()!="smartproductmonitor@gmail.com":return "EMAIL_CONFIGURATION_REQUIRED"
    try:
        from brevo_reporting import send_report
        return send_daily(Ledger(connection(e)),send_report,e)
    except Exception:return "EMAIL_UNCONFIRMED_NO_RETRY"

def read_dashboard(env=None):
    e=os.environ if env is None else env
    try:
        conn=connection(e,"DATABASE_READER_URL","monitor_reader")
        return PostgresLedger(conn)._call("SELECT stage5p.dashboard()")
    except Exception:return None

def render_workspace(st):
    st.header("UK automated research — Stage 5P")
    st.caption("Authorized private evidence only. Rank changes are demand proxies, not verified sales.")
    data=read_dashboard()
    if not isinstance(data,dict):
        st.warning("Restricted reader connection or Stage 5P schema not available. No provider request was made.");return
    st.write("Campaign:",data.get("policy_state","UNKNOWN"))
    st.write("Authorization expires (UTC):",data.get("ends_at"))
    cols=st.columns(3)
    for col,label,key in zip(cols,("Runs reserved","Known charged tokens","Verified opportunities"),("runs","known_tokens","verified_opportunities")):col.metric(label,data.get(key,0))
    st.write("Latest daily runs (accounting):")
    st.dataframe(data.get("history",[]),use_container_width=True,hide_index=True)
    st.write("Current private product screens (expire within two hours)")
    st.caption("Refresh this page to recheck evidence expiry; previously rendered rows may remain on screen until refreshed.")
    rows=data.get("evidence",[])
    if rows:st.dataframe(rows,use_container_width=True,hide_index=True)
    else:st.info("No currently visible screens. No evidence is not proof of no demand.")
    st.warning("Offer counts are listing-level proxies; cost ceilings are illustrative GBP scenarios. Actual supplier landed cost, fees, VAT, FX, market-wide competition, product safety, IP and private label/generic feasibility remain unverified. No purchases enabled.")
    st.write("Daily email accounting:",data.get("email",[]))
    st.caption("ACCEPTED means provider acceptance, not inbox receipt. Unconfirmed records are never automatically resent.")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--mode",required=True,choices=("live","purge","email"))
    a=p.parse_args()
    result={"live":run_live,"purge":purge,"email":run_email}[a.mode]()
    print(result)
    raise SystemExit(0 if result in (SUCCESS,PURGED,EMAIL_SUCCESS,"CLAIM_BLOCKED","EMAIL_NOT_CLAIMED") else 1)

