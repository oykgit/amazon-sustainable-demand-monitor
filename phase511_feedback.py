"""Offline version-linked post-launch monitoring. No actual product release or collection."""
import argparse
from collections import Counter
import copy
import datetime as dt
from decimal import Decimal as D, ROUND_HALF_UP, localcontext
import hashlib
import json
from pathlib import Path
import re

from phase52_architecture import canonical, stamp
from phase55_competitor_gap import demo_inputs,NOW,START,END
from phase57_branding import build_brief
from phase58_economics import assess,demo_scenario,number,CHANNELS
from phase59_manufacturer import demo_directory
from phase510_launch import prepare_launch

VERSION="5.11.1"
SOURCE="FIXTURE_POST_LAUNCH_SUMMARIES"
TOPICS=("DURABILITY","MATERIALS","QUALITY","FUNCTIONALITY","ERGONOMICS","DESIGN","DIMENSIONS","BRANDING","PACKAGING","SUSTAINABILITY","VALUE","INSTRUCTIONS","DELIVERY","SELLER_SERVICE","SAFETY")
REASONS=("PRODUCT_QUALITY_REPORTED","PACKAGING_REPORTED","MATERIAL_REPORTED","FIT_REPORTED","DELIVERY_REPORTED","EXPECTATION_REPORTED","OTHER_REPORTED")
MIN_SAMPLE=30
RETURN_LAG_DAYS=30
MIN_CHANGE_PP=D("5")
MIN_RATING_CHANGE=D(".30")
INVESTIGATIONS={
    "PACKAGING":"Investigate original protective packaging or packing process changes if package-related cause is confirmed.",
    "BRANDING":"Investigate original presentation and information hierarchy if a branding issue is confirmed.",
    "DURABILITY":"Investigate independent structural or process changes after qualified failure analysis.",
    "MATERIALS":"Investigate material specification and processing only after qualified cause and safety review.",
    "QUALITY":"Investigate manufacturing process and QC traceability before defining any modification.",
    "FUNCTIONALITY":"Investigate task-specific design changes after confirming the use case.",
    "ERGONOMICS":"Investigate independently designed usability alternatives after confirming user requirements.",
    "DESIGN":"Investigate original design alternatives without copying competitors.",
    "DIMENSIONS":"Investigate dimensional fit and intended-use evidence before changing dimensions.",
    "SUSTAINABILITY":"Investigate material reduction only with verified protection and environmental evidence.",
    "VALUE":"Investigate cost, product performance and willingness to pay before changing the product.",
    "INSTRUCTIONS":"Investigate clearer independently drafted instructions after qualified review.",
    "DELIVERY":"Investigate delivery process; do not treat delivery concerns as manufacturing defects.",
    "SELLER_SERVICE":"Investigate service process; do not treat service concerns as manufacturing defects."}
ROW_FIELDS={"source","source_id","evidence_kind","marketplace","version_id","specification_sha256","channel","period_start","period_end","observed_through","collected_at","expires_at","batch_id","units_shipped","units_returned","return_reasons","rating_counts","negative_topic_counts","net_receipts_eur","cycle_costs_eur","financial_basis"}

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

def _count(v,field):
    if v is None:return None
    if type(v) is not int or not 0<=v<=1000000:raise ValueError("invalid count: "+field)
    return v

def _fmt(v):
    return format(v.quantize(D(".01"),rounding=ROUND_HALF_UP),"f") if v is not None else None

def _rate(n,d):
    return D(100)*n/d if n is not None and d is not None and d>0 else None

def _delta(a,b):
    return b-a if a is not None and b is not None else None

def _sum(vals):
    return None if any(v is None for v in vals) else sum(vals)

def _map(raw,keys,field):
    if raw is None:return None
    if not isinstance(raw,dict) or not set(raw)<=set(keys):raise ValueError("invalid "+field)
    return {k:_count(raw.get(k),k) for k in keys}

def _validate_window(period):
    if not isinstance(period,dict) or set(period)!={"version_id","specification_sha256","released_at","start","end"}:
        raise ValueError("period contract")
    released,a,b=map(stamp,(period["released_at"],period["start"],period["end"]))
    if not released<=a<b or not all(t.hour==t.minute==t.second==t.microsecond==0 for t in (released,a,b)):
        raise ValueError("invalid window or release")
    if (b-a).days>366:raise ValueError("window duration")
    return a,b

def _validate_row(raw,period,asof):
    if not isinstance(raw,dict) or set(raw)!=ROW_FIELDS:raise ValueError("row fields")
    if raw["source"]!=SOURCE or raw["evidence_kind"]!="SIMULATED" or raw["marketplace"]!="UK" or raw["channel"] not in CHANNELS:
        raise ValueError("source or scope")
    if not isinstance(raw["source_id"],str) or not re.fullmatch(r"FIXTURE:[A-Z0-9:_-]{1,100}",raw["source_id"]):raise ValueError("source identity")
    if raw["batch_id"] is not None and (not isinstance(raw["batch_id"],str) or not re.fullmatch(r"SIM-BATCH-[A-Z0-9-]{1,60}",raw["batch_id"])):raise ValueError("batch identity")
    if (raw["version_id"],raw["specification_sha256"],stamp(raw["period_start"]),stamp(raw["period_end"]))!=(period["version_id"],period["specification_sha256"],stamp(period["start"]),stamp(period["end"])):
        raise ValueError("version or period mismatch")
    end=stamp(raw["period_end"]); cutoff=end+dt.timedelta(days=RETURN_LAG_DAYS)
    observed,collected,expiry,t=map(stamp,(raw["observed_through"],raw["collected_at"],raw["expires_at"],asof))
    # Exactly matched observation lag; stale/future data never treated as current.
    if observed!=cutoff or not observed<=collected<=t<expiry:raise ValueError("immature, future or expired cohort evidence")
    shipped=_count(raw["units_shipped"],"units_shipped");returned=_count(raw["units_returned"],"units_returned")
    if returned is not None and (shipped is None or returned>shipped):raise ValueError("returns denominator")
    reasons=_map(raw["return_reasons"],REASONS,"return reasons")
    if reasons is not None and (returned is None or sum(v for v in reasons.values() if v is not None)>returned):raise ValueError("return reasons exceed exclusive returned units")
    ratings=_map(raw["rating_counts"],tuple(str(i) for i in range(1,6)),"rating counts")
    n=_sum(list(ratings.values())) if ratings is not None else None
    topics=_map(raw["negative_topic_counts"],TOPICS,"topic counts")
    if topics is not None and any(v is not None and (n is None or v>n) for v in topics.values()):raise ValueError("topic review denominator")
    if raw["financial_basis"]!="FIXTURE_NET_RECEIPTS_AFTER_REFUNDS_AND_SCENARIO_SALES_TAX_FULL_CYCLE_COSTS_BEFORE_INCOME_TAX":
        raise ValueError("financial basis")
    receipts=None if raw["net_receipts_eur"] is None else number(raw["net_receipts_eur"],"receipts",upper=D("100000"))
    costs=None if raw["cycle_costs_eur"] is None else number(raw["cycle_costs_eur"],"costs",upper=D("100000"))
    # Financial values are optional but cannot claim net receipts on no known retained shipments.
    if receipts is not None and (shipped is None or returned is None or (shipped==returned and receipts>0)):
        raise ValueError("receipts without retained shipments")
    return {"source_id":raw["source_id"],"source_digest":digest(raw),"batch_id":raw["batch_id"],
            "shipped":shipped,"returned":returned,"reasons":reasons,"ratings":ratings,"review_n":n,"topics":topics,
            "receipts":receipts,"costs":costs,"observed_through":raw["observed_through"]}

def _metrics(r):
    if r is None:return None
    n=r["review_n"]
    rating=(sum(D(k)*v for k,v in r["ratings"].items())/n) if n else None
    profit=r["receipts"]-r["costs"] if r["receipts"] is not None and r["costs"] is not None else None
    known=sum(v for v in r["reasons"].values() if v is not None) if r["reasons"] is not None else None
    return {"units_shipped":r["shipped"],"units_returned":r["returned"],"return_rate_pct":_fmt(_rate(r["returned"],r["shipped"])),
            "return_reason_counts":r["reasons"],"unattributed_return_count":r["returned"]-known if known is not None and r["returned"] is not None else None,
            "review_count":n,"rating_counts":r["ratings"],"mean_rating":_fmt(rating),
            "negative_topics":{k:{"review_mentions":v,"review_denominator":n,"review_mention_pct":_fmt(_rate(v,n))} for k,v in r["topics"].items()} if r["topics"] is not None else None,
            "net_receipts_eur":_fmt(r["receipts"]),"cycle_costs_eur":_fmt(r["costs"]),"cycle_profit_before_income_tax_eur":_fmt(profit),
            "source_id":r["source_id"],"source_digest":r["source_digest"],"batch_id":r["batch_id"],"observed_through":r["observed_through"]}

def _alert(kind,ch,topic,b,a,bden,aden,delta,refs,action):
    return {"type":kind,"channel":ch,"topic":topic,"before_count":b,"after_count":a,
            "before_denominator":bden,"after_denominator":aden,"change":_fmt(delta),
            "source_refs":refs,"action":action,"status":"SIMULATED_REVIEW_SIGNAL_ONLY","causal_claim":False,
            "automatic_modification_authorized":False}

def _compare(ch,b,a):
    out={"channel":ch,"before":_metrics(b),"after":_metrics(a),"changes":None,"alerts":[],"status":"PENDING_EVIDENCE"}
    for label, cohort in (("BEFORE",b),("AFTER",a)):
        if cohort is not None and cohort["topics"] is not None and (cohort["topics"].get("SAFETY") or 0)>0:
            alert=_alert("SAFETY_CONTEXT_REVIEW",ch,"SAFETY",cohort["topics"]["SAFETY"] if label=="BEFORE" else None,
                         cohort["topics"]["SAFETY"] if label=="AFTER" else None,
                         cohort["review_n"] if label=="BEFORE" else None,cohort["review_n"] if label=="AFTER" else None,None,
                         [cohort["source_digest"]],"Qualified safety review; no automatic release or modification.")
            alert["period_role"]=label
            out["alerts"].append(alert)
    if a is None or b is None:return out
    refs=[b["source_digest"],a["source_digest"]]
    enough_sales=all(x["shipped"] is not None and x["shipped"]>=MIN_SAMPLE and x["returned"] is not None for x in (b,a))
    enough_reviews=all(x["review_n"] is not None and x["review_n"]>=MIN_SAMPLE for x in (b,a))
    rd=_delta(_rate(b["returned"],b["shipped"]),_rate(a["returned"],a["shipped"]))
    def rating(x):return sum(D(k)*v for k,v in x["ratings"].items())/x["review_n"] if x["review_n"] else None
    rat=_delta(rating(b),rating(a))
    def profit(x):return x["receipts"]-x["costs"] if x["receipts"] is not None and x["costs"] is not None else None
    dc={}
    for t in TOPICS:
        x=b["topics"].get(t) if b["topics"] is not None else None
        y=a["topics"].get(t) if a["topics"] is not None else None
        d=_delta(_rate(x,b["review_n"]),_rate(y,a["review_n"]))
        dc[t]={"before_mentions":x,"after_mentions":y,"before_denominator":b["review_n"],"after_denominator":a["review_n"],"change_pp":_fmt(d),"coverage":"PROVISIONAL_SYNTHETIC" if enough_reviews and d is not None else "PENDING_EVIDENCE"}
        if t!="SAFETY" and enough_reviews and d is not None and d>=MIN_CHANGE_PP:
            out["alerts"].append(_alert("EMERGING_COMPLAINT_SIGNAL",ch,t,x,y,b["review_n"],a["review_n"],d,refs,
                "Investigate product, packaging, manufacturing, seller or delivery context as applicable; verify cause and evidence before proposing a new version."))
    if enough_sales and rd is not None and rd>=MIN_CHANGE_PP:
        out["alerts"].append(_alert("RETURN_RATE_INCREASE",ch,None,b["returned"],a["returned"],b["shipped"],a["shipped"],rd,refs,"Review attributed and unattributed return reasons; do not infer defects."))
    if enough_reviews and rat is not None and rat<=-MIN_RATING_CHANGE:
        out["alerts"].append(_alert("RATING_DECLINE",ch,None,None,None,b["review_n"],a["review_n"],rat,refs,"Investigate review coverage, version linkage and context."))
    reason_changes={}
    for reason in REASONS:
        x=b["reasons"].get(reason) if b["reasons"] is not None else None
        y=a["reasons"].get(reason) if a["reasons"] is not None else None
        reason_changes[reason]={"before_count":x,"after_count":y,"before_return_denominator":b["returned"],"after_return_denominator":a["returned"],
                               "change_share_pp":_fmt(_delta(_rate(x,b["returned"]),_rate(y,a["returned"]))),
                               "status":"DESCRIPTIVE_REPORTED_REASON_NOT_CONFIRMED_CAUSE" if x is not None and y is not None else "PENDING_EVIDENCE"}
    out["changes"]={"return_reason_changes":reason_changes,"financial_comparison_status":"DESCRIPTIVE_SYNTHETIC" if profit(b) is not None and profit(a) is not None else "PENDING_COST_EVIDENCE","shipped_units":_delta(b["shipped"],a["shipped"]),"return_rate_change_pp":_fmt(rd),
                    "mean_rating_change":_fmt(rat),"cycle_profit_change_eur":_fmt(_delta(profit(b),profit(a))),"topic_changes":dc,
                    "sales_sample_gate":"PROVISIONAL_SYNTHETIC" if enough_sales else "PENDING_EVIDENCE",
                    "review_sample_gate":"PROVISIONAL_SYNTHETIC" if enough_reviews else "PENDING_EVIDENCE"}
    out["status"]="DESCRIPTIVE_SYNTHETIC_COMPARISON" if enough_sales and enough_reviews else "LIMITED_SAMPLE_OR_EVIDENCE"
    return out

def _baseline(launch):
    spec=next(d["body"] for d in launch["documents"] if d["document_type"]=="PRODUCT_SPECIFICATION")
    # Independent hypothetical prior version, not a released product record.
    h=digest({"scope":spec["comparison_group"],"kind":"HYPOTHETICAL_PRIOR_VERSION"})
    return "SIM-BASE-"+h[:24],h

def monitor(products,rows,now,period_start,period_end,scenario,directory,feedback):
    with localcontext() as ctx:
        ctx.prec=40
        launch=prepare_launch(products,rows,now,period_start,period_end,scenario,directory)
        if not isinstance(feedback,dict) or set(feedback)!={"source","evidence_kind","launch_sha256","simulation_as_of","before","after","rows"}:
            raise ValueError("feedback contract")
        if feedback["source"]!=SOURCE or feedback["evidence_kind"]!="SIMULATED" or feedback["launch_sha256"]!=digest(launch):
            raise ValueError("feedback source or launch binding")
        if not isinstance(feedback["rows"],list) or len(feedback["rows"])>100:raise ValueError("feedback size")
        result={"status":"OFFLINE_POST_LAUNCH_MONITORING_READY","schema_version":VERSION,"evidence_kind":"SIMULATED","marketplace":"UK",
                "phase510_report_sha256":digest(launch),"feedback_sha256":digest(feedback),
                "simulation_as_of":feedback["simulation_as_of"],"actual_launch_status":launch["launch_status"],
                "actual_product_released":False,"actual_asin":None,"actual_sku":None,"actual_sales":None,"actual_reviews":None,
                "actual_returns":None,"actual_profit_eur":None,"causal_effect":None,
                "independent_evaluation":"PENDING_PHASE54_LABELLED_EVALUATION","feedback_basis":"Synthetic summary labels; no actual review text or verified aspect polarity.",
                "comparison_status":"PENDING_EVIDENCE","periods":None,"comparisons":[],"alerts":[],"sales_mix":None,
                "seasonality_status":"UNCONTROLLED_DIFFERENT_CALENDAR_WINDOWS",
                "comparison_warning":"Descriptive simulated cohort comparison only. Different calendar periods, buyers, listing age, sales mix and other confounders may explain differences; no causal or statistical significance claim.",
                "duplicates_suppressed":0,"next_version_investigations":[],"recommendation_status":"NO_AUTOMATIC_PRODUCT_MODIFICATION",
                "provider_requests":0,"production_writes":0,"authorized_spend_eur":0,"emails_sent":0,"orders_placed":0,
                "live_enabled":False,"production_ready":False,"commercial_eligible":False,"purchases_enabled":False,"manufacturing_authorized":False}
        asof=feedback["simulation_as_of"];stamp(asof)
        if launch["post_launch_handoff"] is None:
            if feedback["rows"] or feedback["before"] is not None or feedback["after"] is not None:raise ValueError("no specification for simulation")
            return result
        b,a=feedback["before"],feedback["after"]
        bstart,bend=_validate_window(b);astart,aend=_validate_window(a)
        if bend>astart or bend-bstart!=aend-astart:raise ValueError("overlap or unequal comparison windows")
        if stamp(a["released_at"])<bend:raise ValueError("version overlap")
        if (b["version_id"],b["specification_sha256"])!=_baseline(launch) or (a["version_id"],a["specification_sha256"])!=(launch["product_version_id"],launch["specification_sha256"]):
            raise ValueError("unbound simulated version")
        if a["version_id"]==b["version_id"]:raise ValueError("same version")
        if stamp(asof)<aend+dt.timedelta(days=RETURN_LAG_DAYS):raise ValueError("immature comparison")
        result["periods"]={"before":b,"after":a,"return_followup_days":RETURN_LAG_DAYS,"window_days":(bend-bstart).days,
                           "release_basis":"SIMULATED_RELEASES_ONLY_NOT_ACTUAL_LAUNCH"}
        seen={}; strata={}
        for raw in feedback["rows"]:
            if not isinstance(raw,dict):raise ValueError("invalid row")
            period=b if raw.get("version_id")==b["version_id"] else a if raw.get("version_id")==a["version_id"] else None
            if period is None:raise ValueError("unknown version")
            row=_validate_row(raw,period,asof);sid=row["source_id"];sha=row["source_digest"]
            if sid in seen:
                if seen[sid]!=sha:raise ValueError("conflicting duplicate source")
                result["duplicates_suppressed"]+=1;continue
            seen[sid]=sha
            key=(period["version_id"],raw["channel"])
            if key in strata:raise ValueError("overlapping channel summary")
            strata[key]=row
        for c in CHANNELS:
            comparison=_compare(c,strata.get((b["version_id"],c)),strata.get((a["version_id"],c)))
            result["comparisons"].append(comparison);result["alerts"].extend(comparison["alerts"])
        bcounts=[strata.get((b["version_id"],c),{}).get("shipped") for c in CHANNELS]
        acounts=[strata.get((a["version_id"],c),{}).get("shipped") for c in CHANNELS]
        bs,ats=_sum(bcounts),_sum(acounts)
        mix=[]
        for i,c in enumerate(CHANNELS):
            x,y=_rate(bcounts[i],bs),_rate(acounts[i],ats);d=_delta(x,y)
            mix.append({"channel":c,"before_share_pct":_fmt(x),"after_share_pct":_fmt(y),"change_pp":_fmt(d),
                        "material_shift":abs(d)>=D("10") if d is not None else None})
        result["sales_mix"]={"before_total_shipped":bs,"after_total_shipped":ats,"channels":mix,
                             "status":"PENDING_EVIDENCE" if not bs or not ats else "SHIFT_FLAGGED" if any(m["material_shift"] for m in mix) else "NO_LARGE_CHANNEL_SHIFT_IN_FIXTURE",
                             "pooled_rate_comparison":None,"basis":"Within-channel comparisons only; buyer/order composition and seasonality remain uncontrolled."}
        if all(c["status"]=="DESCRIPTIVE_SYNTHETIC_COMPARISON" for c in result["comparisons"]):
            result["comparison_status"]="DESCRIPTIVE_SYNTHETIC_COMPARISON"
        elif any(c["before"] or c["after"] for c in result["comparisons"]):
            result["comparison_status"]="LIMITED_SAMPLE_OR_EVIDENCE"
        result["recommendation_status"]="SAFETY_REVIEW_REQUIRED" if any(x["type"]=="SAFETY_CONTEXT_REVIEW" for x in result["alerts"]) else "INVESTIGATE_AND_VALIDATE_NEW_VERSION" if result["alerts"] else "PENDING_EVIDENCE" if result["comparison_status"]!="DESCRIPTIVE_SYNTHETIC_COMPARISON" else "NO_THRESHOLD_SIGNAL_IN_AVAILABLE_FIXTURE_NOT_PROOF_OF_NO_ISSUE"
        # Only a review worklist. Do not prescribe an actual product change
        # and do not produce even concept suggestions while a safety flag is open.
        if result["recommendation_status"]=="INVESTIGATE_AND_VALIDATE_NEW_VERSION":
            grouped={}
            for alert in result["alerts"]:
                key=alert["topic"] or alert["type"]
                grouped.setdefault(key,[]).append(alert)
            for key, signals in sorted(grouped.items()):
                result["next_version_investigations"].append({
                    "topic":key,"current_version_id":a["version_id"],
                    "evidence_digests":sorted({v for signal in signals for v in signal["source_refs"]}),
                    "channels":sorted({signal["channel"] for signal in signals}),
                    "direction":INVESTIGATIONS.get(key,"Investigate attribution and customer context before considering a specific change."),
                    "status":"UNVERIFIED_INVESTIGATION_HYPOTHESIS_ONLY",
                    "required_before_change":["Verify lawful real evidence and causal/context attribution","Retest retained feature performance",
                    "Repeat Phase 5.6–5.10 safety/IP/quality/economics and owner approval gates"],
                    "new_specification_authorized":False})
        return result

def demo_feedback(launch):
    if launch["post_launch_handoff"] is None:
        return {"source":SOURCE,"evidence_kind":"SIMULATED","launch_sha256":digest(launch),"simulation_as_of":"2027-04-01T00:00:00Z","before":None,"after":None,"rows":[]}
    b_id,b_hash=_baseline(launch)
    b={"version_id":b_id,"specification_sha256":b_hash,"released_at":"2027-01-01T00:00:00Z","start":"2027-01-01T00:00:00Z","end":"2027-01-29T00:00:00Z"}
    a={"version_id":launch["product_version_id"],"specification_sha256":launch["specification_sha256"],"released_at":"2027-01-29T00:00:00Z","start":"2027-01-29T00:00:00Z","end":"2027-02-26T00:00:00Z"}
    data=[]
    for name,p in (("BEFORE",b),("AFTER",a)):
        for ch in CHANNELS:
            after=name=="AFTER";fba=ch=="FBA"
            n=80 if fba and after else 60 if fba else 40 if after else 60
            returned=8 if fba and after else 12 if fba else 6
            rating={"1":3,"2":3,"3":6,"4":12,"5":16} if after else {"1":5,"2":5,"3":10,"4":10,"5":10}
            topics=dict.fromkeys(TOPICS,0)
            topics.update(DURABILITY=4 if after else 10,PACKAGING=10 if after else 3,BRANDING=3 if after else 1)
            data.append({"source":SOURCE,"source_id":"FIXTURE:"+name+":"+ch,"evidence_kind":"SIMULATED","marketplace":"UK",
                         "version_id":p["version_id"],"specification_sha256":p["specification_sha256"],"channel":ch,
                         "period_start":p["start"],"period_end":p["end"],"observed_through":(stamp(p["end"])+dt.timedelta(days=RETURN_LAG_DAYS)).isoformat(),
                         "collected_at":(stamp(p["end"])+dt.timedelta(days=RETURN_LAG_DAYS)).isoformat(),"expires_at":"2027-04-08T00:00:00Z",
                         "batch_id":"SIM-BATCH-"+name,"units_shipped":n,"units_returned":returned,
                         "return_reasons":{"PRODUCT_QUALITY_REPORTED":returned//2,"PACKAGING_REPORTED":1},
                         "rating_counts":rating,"negative_topic_counts":topics,"net_receipts_eur":"600" if fba and after else "400",
                         "cycle_costs_eur":"470" if fba and after else "370",
                         "financial_basis":"FIXTURE_NET_RECEIPTS_AFTER_REFUNDS_AND_SCENARIO_SALES_TAX_FULL_CYCLE_COSTS_BEFORE_INCOME_TAX"})
    return {"source":SOURCE,"evidence_kind":"SIMULATED","launch_sha256":digest(launch),"simulation_as_of":"2027-04-01T00:00:00Z","before":b,"after":a,"rows":data}

def demo():
    p,r=demo_inputs();s=demo_scenario(build_brief(p,r,NOW,START,END));d=demo_directory(assess(p,r,NOW,START,END,s))
    l=prepare_launch(p,r,NOW,START,END,s,d)
    report=monitor(p,r,NOW,START,END,s,d,demo_feedback(l))
    assert report["comparison_status"]=="DESCRIPTIVE_SYNTHETIC_COMPARISON"
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",required=True);a=p.parse_args()
    Path(a.output).write_text(json.dumps(demo(),indent=2,allow_nan=False)+"\n")
    print("OFFLINE_POST_LAUNCH_MONITORING_READY")
