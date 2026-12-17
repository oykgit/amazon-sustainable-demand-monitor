"""Integrated offline intelligence, reports and preview-only orchestration."""
import argparse
import datetime as dt
from decimal import Decimal
import hashlib
import html
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from contextlib import closing

from phase50b_discovery import run as discover
from phase50c_history import build as history
from phase50d_finance import build as finance
from phase50e_supplier import build as sourcing
from phase51f_reporting import build as core_report, fixture as core_fixture, notification
from phase50g_notifications import Ledger, brevo_preview, mock_send
from phase52_architecture import canonical, report as architecture
from phase53_acquisition import demo as acquisition
from phase54_sentiment import demo as sentiment
from phase55_competitor_gap import demo as gap
from phase56_innovation import demo as innovation
from phase57_branding import demo as branding
from phase58_economics import demo as economics
from phase59_manufacturer import demo as manufacturer
from phase510_launch import demo as launch
from phase511_feedback import demo as feedback

ROOT = Path(__file__).resolve().parent
VERSION = "5.12.1"
STATUS = "OFFLINE_INTEGRATED_INTELLIGENCE_READY"
CORE_CLOCK = dt.datetime(2026, 12, 16, tzinfo=dt.timezone.utc)
EXPECTED = {
    "5.0B":"OFFLINE_DISCOVERY_READY", "5.0C":"OFFLINE_HISTORY_READY",
    "5.0D":"OFFLINE_FINANCE_READY", "5.0E":"OFFLINE_SOURCING_READY",
    "5.1F":"OFFLINE_COMMERCIAL_REPORTING_READY", "5.2":"OFFLINE_CUSTOMER_ARCHITECTURE_READY",
    "5.3":"OFFLINE_CUSTOMER_ACQUISITION_READY", "5.4":"OFFLINE_SENTIMENT_ANALYSIS_READY",
    "5.5":"OFFLINE_COMPETITOR_GAP_ANALYSIS_READY", "5.6":"OFFLINE_PRODUCT_INNOVATION_READY",
    "5.7":"OFFLINE_BRANDING_PACKAGING_READY", "5.8":"OFFLINE_IMPROVEMENT_ECONOMICS_READY",
    "5.9":"OFFLINE_MANUFACTURER_MATCHING_READY", "5.10":"OFFLINE_MANUFACTURING_LAUNCH_READY",
    "5.11":"OFFLINE_POST_LAUNCH_MONITORING_READY"}
DENIED = {"live_enabled","live_authorized","production_ready","commercial_eligible",
          "purchases_enabled","purchase_authorized","verified_opportunity","manufacturing_authorized",
          "launch_authorized","prototype_authorized","external_dispatch_authorized","listing_authorized",
          "actual_product_released","commercial_reporting_enabled","scheduler_commissioned"}
ZERO = {"provider_requests","actual_provider_requests","network_requests","network_attempts","paid_calls",
        "paid_calls_authorized","production_writes","production_database_writes","database_writes",
        "emails_sent","orders_placed","authorized_spend_eur","verified_live_opportunities",
        "supplier_messages_sent","rfqs_sent","sample_orders","purchase_orders","listings_created","ads_created"}
BLOCKERS = [
    "Verified authorized provider contracts, data rights, limits and explicit spend approval",
    "Real 12-month demand and competition evidence; UK first, Ireland separate",
    "Independent labelled sentiment evaluation; genuine customer evidence and expiry",
    "Actual financial, VAT, fee, FX, cash-cycle and supplier evidence",
    "Product-specific compliance, IP, samples, quality control and owner decisions",
    "Production role, retention/deletion, scheduler and email delivery acceptance (Phase 5.13)",
]
def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def inspect_safety(value):
    if isinstance(value, dict):
        for k, v in value.items():
            if k in DENIED: require(v is False, "Unsafe authorization: " + k)
            if k in ZERO: require(type(v) is int and v == 0, "Unsafe counter: " + k)
            if k in {"actual_profit_eur","actual_reviews","actual_sales","actual_returns","actual_asin","actual_sku"}:
                require(v is None, "Actual evidence not supported: " + k)
            inspect_safety(v)
    elif isinstance(value, list):
        for item in value: inspect_safety(item)

def validate_reports(reports):
    require(set(reports)==set(EXPECTED), "Stage inventory mismatch")
    for phase, status in EXPECTED.items():
        r=reports[phase]
        require(r.get("status")==status and r.get("production_ready") is False,
                "Unready stage: "+phase)
        inspect_safety(r)
    for p in ("5.5","5.6","5.7","5.8","5.9","5.10","5.11"):
        require(reports[p].get("evidence_kind")=="SIMULATED" and reports[p].get("marketplace")=="UK","Customer scope mismatch")
    for p, upstream, field in (("5.6","5.5","phase55_report_sha256"),("5.7","5.6","phase56_report_sha256"),
                               ("5.8","5.7","phase57_report_sha256"),("5.9","5.8","phase58_report_sha256"),
                               ("5.11","5.10","phase510_report_sha256")):
        require(reports[p].get(field)==digest(reports[upstream]),"Upstream binding mismatch: "+p)
    for p, key in (("5.6","phase56_sha256"),("5.7","phase57_sha256"),("5.8","phase58_sha256"),("5.9","phase59_sha256")):
        require(reports["5.10"]["upstream_digests"].get(key)==digest(reports[p]),"Launch binding mismatch: "+p)
    require(reports["5.0C"]["discovery_sha256"]==reports["5.0B"]["source_sha256"],"Discovery binding mismatch")
    identities=[[(p["asin"],p["title"]) for p in reports[phase]["products"]] for phase in ("5.0B","5.0C","5.0D","5.0E")]
    require(all(x==identities[0] for x in identities),"Legacy product mismatch")
    require(len(set(identities[0]))==len(identities[0]),"Duplicate legacy product")
    require(reports["5.10"]["launch_status"]=="BLOCKED_NOT_AUTHORIZED" and
            reports["5.11"]["actual_launch_status"]=="BLOCKED_NOT_AUTHORIZED","Unexpected launch status")

def run_stages(root=ROOT):
    root=Path(root)
    feed=root/"fixtures/phase50b/feed.json"
    h,f,s=[json.loads((root/path).read_text()) for path in
           ("fixtures/phase50c/history.json","fixtures/phase50d/finance.json","fixtures/phase50e/sourcing.json")]
    # Explicit offline mode and empty provider config, no DB connection or scheduler mutation.
    return {"5.0B":discover("offline",feed,{}),"5.0C":history(feed,h),
            "5.0D":finance(feed,h,f),"5.0E":sourcing(feed,h,f,s),
            "5.1F":core_report(core_fixture(CORE_CLOCK),CORE_CLOCK),
            "5.2":architecture(root),"5.3":acquisition(),"5.4":sentiment(),"5.5":gap(),
            "5.6":innovation(),"5.7":branding(),"5.8":economics(),"5.9":manufacturer(),
            "5.10":launch(),"5.11":feedback()}

def summarize(reports):
    validate_reports(reports)
    d,h,f,s=[reports[p] for p in ("5.0B","5.0C","5.0D","5.0E")]
    legacy=[]
    for a,b,c,e in zip(d["products"],h["products"],f["products"],s["products"]):
        legacy.append({"fixture_key":"RESALE:"+a["asin"],"product":a["title"],"discovery":a["status"],
                       "history":b["status"],"finance":c["status"],"sourcing":e["status"],
                       "synthetic_months":(b.get("metrics") or {}).get("months_present"),
                       "modeled_unit_profit_eur":(c.get("metrics") or {}).get("unit_profit_eur"),
                       "simulated_quote_preferences":e["preferences"],"verified_opportunity":False})
    r=reports["5.1F"]["summary"]
    core=[{"fixture_key":"CORE:"+c["asin"]+":"+str(c["budget_eur"]),"budget_eur":c["budget_eur"],
           "preferred_simulated_option":c["preferred_simulated_option"],
           "history_missing":c["history_missing"]} for c in r["candidates"]]
    g,i,b,e,m,l,z=[reports[p] for p in ("5.5","5.6","5.7","5.8","5.9","5.10","5.11")]
    cases=[]
    for c in e["cases"]:
        base=next((x for x in c["scenarios"] if x["scenario"]=="BASE"),None)
        profits=[Decimal(x["cycle_profit_before_income_tax_eur"]) for x in c["scenarios"] if x.get("cycle_profit_before_income_tax_eur") is not None]
        cases.append({"strategy":c["strategy"],"channel":c["channel"],"variant":c["variant"],
                      "base_cycle_profit_eur":base.get("cycle_profit_before_income_tax_eur") if base else None,
                      "lowest_modeled_cycle_profit_eur":format(min(profits),"f") if profits else None,
                      "profitable_in_all_scenarios":c["profitable_in_all_scenarios"],
                      "reserve_protected_in_all_scenarios":c["reserve_protected_in_all_scenarios"],
                      "commercial_eligible":False})
    comparison=[]
    for c in z["comparisons"]:
        row={"channel":c["channel"],"status":c["status"]}
        for side in ("before","after"):
            v=c.get(side) or {}
            row[side+"_return_rate_pct"]=v.get("return_rate_pct")
            row[side+"_mean_rating"]=v.get("mean_rating")
            row[side+"_packaging_mentions_pct"]=(v.get("negative_topics") or {}).get("PACKAGING",{}).get("review_mention_pct")
        comparison.append(row)
    design={"fixture_key":"DEVELOPMENT:SILICONE_SPATULA","comparison_group":g["comparison_group"],
            "comparison_period":g["comparison_period"],"coverage":g["aggregate_only"]["coverage"],
            "independent_evaluation":g["independent_evaluation"],
            "investigation_topics":[x["topic"] for x in i["investigations"]],
            "improvement_topics":[{"topic":x["topic"],"proposal_id":x["proposal_id"]} for x in i["proposals"]],
            "branding_status":b["brief_status"],"budget_eur":e["budget_eur"],
            "reserve_eur":e["protected_reserve_eur"],"cases":cases,
            "suppliers":[{"supplier_id":x["supplier_id"],"name":x["identity"]["legal_name"],"status":x["status"]} for x in m["suppliers"]],
            "actual_supplier_selection":None,"draft_version_id":l["product_version_id"],
            "draft_document_types":[x["document_type"] for x in l["documents"]],
            "launch_status":l["launch_status"],"launch_blockers":l["launch_blockers"],
            "feedback_comparisons":comparison,"feedback_status":z["comparison_status"],
            "feedback_simulation_as_of":z["simulation_as_of"],"feedback_warning":z["comparison_warning"],
            "feedback_alerts":[{"type":a["type"],"channel":a["channel"],"topic":a["topic"],"source_refs":a["source_refs"]} for a in z["alerts"]],
            "next_version_investigations":[{"topic":x["topic"],"direction":x["direction"],"evidence_digests":x["evidence_digests"]} for x in z["next_version_investigations"]],
            "sales_mix_status":z["sales_mix"]["status"]}
    return {"status":STATUS,"schema_version":VERSION,"mode":"SIMULATED_OFFLINE_ONLY","marketplace":"UK",
            "actual_verified_opportunities":0,"actual_profit_eur":None,"actual_reviews":None,
            "actual_sales":None,"actual_supplier_selection":None,"real_evidence_freshness":"NOT_ESTABLISHED",
            "fixture_time_basis":"Fixed independent scenario clocks, not current market data",
            "resale_as_of":h["as_of"],"core_simulation_as_of":CORE_CLOCK.isoformat(),
            "identity_policy":"Separate RESALE, CORE and DEVELOPMENT namespaces; no cross-track product join",
            "stages":[{"phase":p,"status":reports[p]["status"],"sha256":digest(reports[p])} for p in EXPECTED],
            "architecture_inventory":reports["5.2"]["inventory"],
            "resale":legacy,"core_commercial_scenarios":core,"development":design,
            "acquisition_preview":{"status":reports["5.3"]["status"],"duplicate_replay":reports["5.3"]["replay"]["status"],
                                   "aggregate_topics":reports["5.4"]["aggregate_topics"],"evaluation":reports["5.4"]["evaluation"]},
            "remaining_gates":BLOCKERS,"live_enabled":False,"production_ready":False,"purchases_enabled":False,
            "commercial_eligible":False,"provider_requests":0,"production_writes":0,"emails_sent":0,
            "authorized_spend_eur":0,"scheduler_live_commissioned":False,"delivery_status":"PREVIEW_ONLY"}

def build(root=ROOT):
    return summarize(run_stages(root))

def preview_notifications(report, day):
    require(type(day) is dt.date,"UTC date required")
    require(report.get("status")==STATUS and report.get("mode")=="SIMULATED_OFFLINE_ONLY","Invalid report")
    inspect_safety(report)
    week=day.isocalendar()
    payload={"snapshot_sha256":digest(report),"mode":report["mode"],"actual_verified_opportunities":0,
             "actual_profit_eur":None,"fixture_time_basis":report["fixture_time_basis"],
             "resale":report["resale"],"development":report["development"],"remaining_gates":report["remaining_gates"]}
    ns=[notification("DAILY_SUMMARY","PHASE512:UK",payload,day.isoformat()),
        notification("WEEKLY_SUMMARY","PHASE512:UK",dict(payload,aggregation="CURRENT_FIXTURE_SNAPSHOT_ONLY"),f"{week.year}-W{week.week:02d}"),
        notification("EVIDENCE_GAP","PHASE512:UK",{"remaining_gates":report["remaining_gates"]},day.isoformat()),
        notification("SYSTEM_WARNING","PHASE512:UK",{"live_scheduler":"NOT_COMMISSIONED","delivery":"PREVIEW_ONLY","actual_evidence_freshness":"UNKNOWN"},day.isoformat())]
    for x in report["development"]["feedback_alerts"]:
        key="PHASE512:FIXTURE:"+x["channel"]+":"+x["type"]+":"+(x["topic"] or "GENERAL")
        ns.append(notification("EVIDENCE_GAP",key,x,day.isoformat()))
    require(len({x["notification_id"] for x in ns})==len(ns),"Duplicate notification identity")
    return ns

def rehearsal(notices):
    """Reuse the existing ledger, no actual provider/production transport."""
    with closing(sqlite3.connect(":memory:")) as conn:
        ledger=Ledger(conn); ledger.init()
        require(all(ledger.enqueue(n)=="INSERTED" for n in notices),"Initial preview enqueue")
        require(all(ledger.enqueue(n)=="DUPLICATE" for n in notices),"Duplicate preview enqueue")
        keys=[n["notification_id"] for n in notices[:3]]
        require(mock_send(ledger,keys[0],lambda _p,k:"mock-"+k)=="MOCK_ACCEPTED","Mock acceptance")
        require(ledger.reconcile_mock_delivery(keys[0],"mock-"+keys[0]),"Mock delivery reconciliation")
        def timeout(_p,_k): raise TimeoutError("fixture ambiguity")
        require(mock_send(ledger,keys[1],timeout)=="REVIEW_REQUIRED","Uncertain mock outcome")
        require(ledger.claim(keys[2]) is not None,"Interrupted claim")
        require(all(mock_send(ledger,k,lambda _p,key:"mock-"+key)=="NOT_CLAIMED" for k in keys),"Unsafe retry")
        return {"previews":len(notices),"duplicate_previews_suppressed":len(notices),
                "mock_deliveries":1,"ambiguous_mock_outcomes":1,"interrupted_mock_claims":1,
                "automatic_retries":0,"emails_sent":0,"state_scope":"DISPOSABLE_IN_MEMORY_REHEARSAL"}

def render_html(report):
    """Escaped summaries only, no raw review snippets, scripts or external resources."""
    esc=lambda v:html.escape(str(v),quote=True)
    def table(rows, fields):
        return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(title)+'</th>' for _,title in fields)+'</tr></thead><tbody>'+''.join(
            '<tr>'+''.join('<td>'+esc("Unknown" if row.get(key) is None else row[key])+'</td>' for key,_ in fields)+'</tr>' for row in rows)+'</tbody></table></div>'
    def section(title, content):
        return '<section><h2>'+esc(title)+'</h2>'+content+'</section>'
    def listing(items):
        return '<ul>'+''.join('<li>'+esc(item)+'</li>' for item in items)+'</ul>'
    d=report["development"]
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Amazon Monitor | Integrated intelligence</title><style>body{font:15px system-ui;background:#f2f5f8;color:#18324b;max-width:1180px;margin:auto;padding:20px}'
            'header{background:#173e5d;color:white;padding:25px;border-radius:12px}section{background:white;border-left:5px solid #19766c;border-radius:8px;margin:16px 0;padding:16px}'
            '.metrics{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}.metric{flex:1;min-width:160px;background:white;padding:16px;border-radius:8px;border-top:4px solid #19766c}.metric strong{font-size:28px;display:block}'
            '.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;text-align:left}th{background:#173e5d;color:white}td,th{padding:10px;border-bottom:1px solid #dce5ec;overflow-wrap:anywhere}tbody tr:nth-child(even){background:#f4f8fa}.warn{color:#8c4817;font-weight:bold}</style>'
            '<header><h1>Integrated intelligence</h1><p>SIMULATED — no actual product, profit, purchase, or launch authorization</p></header>'
            '<div class="metrics"><div class="metric">Integrated stages<strong>'+esc(len(report["stages"]))+'</strong></div><div class="metric">Verified opportunities<strong>0</strong></div><div class="metric">Actual profit<strong>Unknown</strong></div></div>'
            '<p>'+esc(report["identity_policy"])+'; '+esc(report["fixture_time_basis"])+'</p>'
            +section("Reselling discovery & sourcing",table(report["resale"],[("product","Product fixture"),("history","History"),("finance","Finance"),("sourcing","Sourcing"),("modeled_unit_profit_eur","Modeled EUR/unit")]))
            +section("Core budget scenarios",table(report["core_commercial_scenarios"],[("fixture_key","Fixture"),("budget_eur","Budget EUR"),("preferred_simulated_option","Simulated option")]))
            +section("Product development",'<p>'+esc(d["comparison_group"])+' · '+esc(d["branding_status"])+'</p>'+table(d["improvement_topics"],[("topic","Proposed investigation"),("proposal_id","Evidence-linked proposal")]))
            +section("Economics & sourcing",'<p>Simulated cycle results before income tax. Budget EUR '+esc(d["budget_eur"])+'; reserve EUR '+esc(d["reserve_eur"])+'</p>'+table(d["cases"],[("strategy","Strategy"),("channel","Channel"),("variant","Variant"),("base_cycle_profit_eur","Base EUR"),("lowest_modeled_cycle_profit_eur","Lowest modeled EUR")])+table(d["suppliers"],[("name","Fictional supplier"),("status","Assessment")]))
            +section("Launch & feedback",'<p class="warn">'+esc(d["launch_status"])+'</p>'+listing(d["draft_document_types"])+table(d["feedback_comparisons"],[("channel","Channel"),("before_return_rate_pct","Before returns %"),("after_return_rate_pct","After returns %"),("before_packaging_mentions_pct","Before packaging %"),("after_packaging_mentions_pct","After packaging %")])+'<p>'+esc(d["feedback_warning"])+'</p>'+table(d["next_version_investigations"],[("topic","Topic"),("direction","Investigation")]))
            +section("System & activation gates",listing(report["remaining_gates"])+table(report["stages"],[("phase","Phase"),("status","Offline status")]))+'</html>')

def publish(root, report, day):
    """Publish a complete immutable date-labelled bundle; conflicting same-day replay fails closed."""
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    notices=preview_notifications(report,day)
    objects={"phase512-report.json":report,"phase512-email-previews.json":[brevo_preview(n) for n in notices],
             "phase512-rehearsal.json":rehearsal(notices)}
    files={name:(json.dumps(v,indent=2,allow_nan=False,ensure_ascii=False)+"\n").encode() for name,v in objects.items()}
    files["phase512-dashboard.html"]=render_html(report).encode()
    manifest={"utc_run_date":day.isoformat(),"snapshot_sha256":digest(report),
              "files":{k:hashlib.sha256(v).hexdigest() for k,v in sorted(files.items())},
              "status":"COMPLETE_OFFLINE_BUNDLE"}
    files["manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
    target=root/day.isoformat()
    def verify():
        require(target.is_dir() and not target.is_symlink() and set(p.name for p in target.iterdir())==set(files),"Incomplete or conflicting existing bundle")
        require(all((target/k).is_file() and not (target/k).is_symlink() and (target/k).read_bytes()==v for k,v in files.items()),"Conflicting same-day bundle")
        return "ALREADY_PUBLISHED"
    if target.exists(): return verify()
    tmp=Path(tempfile.mkdtemp(prefix=".phase512-",dir=root))
    try:
        for name,value in files.items(): (tmp/name).write_bytes(value)
        try: os.rename(tmp,target)
        except OSError:
            if target.exists(): return verify()
            raise
        return "PUBLISHED"
    finally:
        if tmp.exists(): shutil.rmtree(tmp)

def render_workspace(st):
    st.subheader("Integrated intelligence | Phase 5.12")
    st.warning("OFFLINE SIMULATION — no provider requests, real opportunities, commercial decisions or emails. Fixture dates are not current market evidence.")
    try: r=build()
    except Exception:
        st.error("Integrated evidence unavailable. No results or commercial recommendations have been issued.")
        return
    a,b,c=st.columns(3)
    a.metric("Integrated stages",len(r["stages"])); b.metric("Verified opportunities",0); c.metric("Actual profit","Unknown")
    st.caption(r["identity_policy"])
    tabs=st.tabs(["Reselling","Core scenarios","Product development","Economics & sourcing","Launch & feedback","System & reports"])
    d=r["development"]
    with tabs[0]:
        st.caption("Simulated discovery, 12-month history, finance and sourcing")
        st.dataframe(r["resale"],hide_index=True,use_container_width=True)
    with tabs[1]: st.dataframe(r["core_commercial_scenarios"],hide_index=True,use_container_width=True)
    with tabs[2]:
        st.write(d["comparison_group"]); st.write("Branding status: "+d["branding_status"])
        st.dataframe(d["improvement_topics"],hide_index=True,use_container_width=True)
        st.write("Further investigation:",d["investigation_topics"]); st.caption(d["independent_evaluation"])
    with tabs[3]:
        st.caption("Modeled batch results before income tax; not actual profit. Reserve EUR "+d["reserve_eur"])
        st.dataframe(d["cases"],hide_index=True,use_container_width=True)
        st.dataframe(d["suppliers"],hide_index=True,use_container_width=True)
    with tabs[4]:
        st.error("Actual launch blocked; internal drafts only.")
        st.write("Draft version:",d["draft_version_id"]); st.write(d["draft_document_types"])
        st.caption(d["feedback_warning"]); st.dataframe(d["feedback_comparisons"],hide_index=True,use_container_width=True)
        st.write(d["next_version_investigations"])
    with tabs[5]:
        st.write("Remaining activation gates:",r["remaining_gates"])
        st.dataframe(r["stages"],hide_index=True,use_container_width=True)
        st.caption("Daily/weekly previews are not sent; live scheduler and delivery remain uncommissioned.")
        st.download_button("Download offline report",json.dumps(r,indent=2),"phase512-report.json","application/json")
        st.download_button("Download dashboard preview",render_html(r),"phase512-dashboard.html","text/html")

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--date",type=dt.date.fromisoformat,default=dt.datetime.now(dt.timezone.utc).date())
    a=p.parse_args()
    print(publish(a.output_dir,build(),a.date)); print(STATUS)
