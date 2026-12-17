"""Final offline acceptance; deliberately not a production commissioning authority."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from phase43i_readiness import check_environment
from phase43j_control import LEGACY_SKIPS
from phase51h_acceptance import check_report
from phase512_integration import build, digest, publish, EXPECTED, STATUS, inspect_safety

MINIMUM = 3000  # conservative floor, above the Phase 4.3J baseline of 2562
PG_FLAGS = ("PHASE40F_LOCAL_PG", "PHASE50G_DISPOSABLE_PG",
            "PHASE51B_TEST_PG", "PHASE51D_TEST_PG", "PHASE51G_TEST_PG",
            "PHASE51_RUNTIME_TEST")
REQUIRED = (
    "phase43h_operations", "phase51a_auth", "phase51b_keepa",
    "phase51d_storage", "phase51g_operation", "phase51h_acceptance",
    "phase50b_discovery", "phase50c_history", "phase50d_finance",
    "phase50e_supplier", "phase50g_notifications", "phase50h_pipeline",
    "phase51f_reporting", "phase52_architecture", "phase53_acquisition",
    "phase54_sentiment", "phase55_competitor_gap", "phase56_innovation",
    "phase57_branding", "phase58_economics", "phase59_manufacturer",
    "phase510_launch", "phase511_feedback", "phase512_integration",
    "phase513_acceptance",
)
PENDING = {
    "provider_contracts": "Verify source permissions, UK scope, collection and derived-data rights, retention and deletion obligations, cost and quota; no paid calls without approval.",
    "production_security": "Recheck Neon roles, TLS identity, grants, privacy, expiry, deletion, backups and recovery with separately approved least-privilege checks.",
    "live_acquisition": "Connect authorized provider transport to the actual product and review pipeline, validate genuine evidence and 12 complete months of demand, with unknown evidence held.",
    "sentiment_validation": "Independently human-label an eligible evaluation set of at least 200 excerpts and meet the specified macro-F1 gate; fixture scoring is not independent validation.",
    "unattended_operation": "Resolve scheduler window/reconciliation, confirm durable production history, bounded retries and recovery; verify automatic acquisition and report delivery over observed days.",
    "delivery": "Commission production notification ledger, approved Brevo delivery and private live dashboard; previews are not sent mail.",
    "commercial_validation": "Validate actual fees, taxes, costs, stock cycle, compliance, suppliers, samples and IP, excluding ingestibles; no buying authority.",
    "owner_approval": "Separate explicit provider subscription/spend, production activation and purchase decisions required."
}

def require(condition, label):
    if not condition:
        raise ValueError(label)

def environment(env):
    bad = check_environment(env)
    bad += [k for k in PG_FLAGS if env.get(k) != "1"]
    bad += [k for k in ("PHASE51_APP_ACCESS_TOKEN", "GH_TOKEN") if env.get(k)]
    require(not bad, "OFFLINE_ENVIRONMENT_BLOCKED:" + ",".join(bad))

def regression(xml, log, rc, minimum=MINIMUM):
    require(rc == 0, "PYTEST_NONZERO")
    root = ET.parse(xml).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    require(bool(suites), "MISSING_SUITES")
    cases = list(root.iter("testcase"))
    counts = Counter(tests=len(cases), passed=0, skipped=0, failures=0, errors=0)
    modules = Counter()
    skips = []
    successful = []
    seen = set()
    for c in cases:
        key = (c.get("classname"), c.get("name"))
        require(all(key) and key not in seen, "INVALID_OR_DUPLICATE_CASE")
        seen.add(key)
        flags = [k for k in ("failure","error","skipped") if c.find(k) is not None]
        require(len(flags)<=1, "AMBIGUOUS_RESULT")
        if flags:
            k=flags[0]
            counts[{"failure":"failures","error":"errors","skipped":"skipped"}[k]] += 1
            if k=="skipped":
                reason=c.find(k).get("message")
                require(LEGACY_SKIPS.get(key) is not None and LEGACY_SKIPS[key]==reason,
                        "UNEXPECTED_SKIP:" + str(key) + ":" + str(reason))
                skips.append({"classname":key[0],"name":key[1],"reason":reason})
        else:
            counts["passed"] += 1
            successful.append(key)
            for name in REQUIRED:
                if "test_"+name in key[0].split("."):
                    modules[name]+=1
    require(not counts["errors"] and not counts["failures"], "FAILED_CASES")
    for k in ("failures","errors","skipped"):
        require(sum(int(s.attrib[k]) for s in suites)==counts[k],"XML_COUNT_MISMATCH")
    delta=sum(int(s.attrib["tests"]) for s in suites)-counts["tests"]
    if delta:
        matches=re.findall(r"(?m)^[= ]*(\d+) passed(?:, (\d+) skipped)?, (\d+) subtests passed in ",log)
        require(delta>0 and len(matches)==1 and (int(matches[0][0]),int(matches[0][1] or 0),int(matches[0][2]))==(counts["passed"],counts["skipped"],delta),"SUBTEST_COUNT_MISMATCH")
    require(counts["passed"]>=minimum, "TEST_FLOOR_NOT_MET")
    require(all(modules[name] for name in REQUIRED),"REQUIRED_PHASE_MISSING")
    for module, name in (("test_phase43h_operations","test_pg_enhanced"),
                         ("test_phase50g_notifications","test_concurrent_claim_and_persistence"),
                         ("test_phase51a_auth","test_full_app_denied"),
                         ("test_phase51a_auth","test_session_runtime")):
        require(any(module in c.split(".") and n==name for c,n in successful),"MANDATORY_TEST_MISSING:"+name)
    return {"counts":dict(counts), "subtests_passed":delta,"legacy_skips":skips,
            "mandatory_phase_passes":dict(modules),"minimum_passed":minimum}

def bundle(folder, day):
    report=build()
    inspect_safety(report)
    require(report["status"]==STATUS and report["actual_verified_opportunities"]==0 and
            report["actual_profit_eur"] is None and report["actual_reviews"] is None and
            report["scheduler_live_commissioned"] is False and report["delivery_status"]=="PREVIEW_ONLY",
            "LIVE_EVIDENCE_PROMOTION")
    require({s["phase"] for s in report["stages"]}==set(EXPECTED),"MISSING_STAGE")
    require(publish(folder, report, day)=="PUBLISHED","INITIAL_PUBLISH_FAILED")
    require(publish(folder, report, day)=="ALREADY_PUBLISHED","REPLAY_FAILED")
    target=folder/day.isoformat()
    manifest=json.loads((target/"manifest.json").read_text())
    require(manifest["snapshot_sha256"]==digest(report),"MANIFEST_SNAPSHOT")
    names={"phase512-report.json","phase512-email-previews.json","phase512-rehearsal.json","phase512-dashboard.html"}
    require(set(manifest["files"])==names,"MANIFEST_FILES")
    for name in names:
        require(hashlib.sha256((target/name).read_bytes()).hexdigest()==manifest["files"][name],"MANIFEST_DIGEST")
    rehearsal=json.loads((target/"phase512-rehearsal.json").read_text())
    require(rehearsal["emails_sent"]==0 and rehearsal["automatic_retries"]==0 and
            rehearsal["duplicate_previews_suppressed"]==rehearsal["previews"],"DELIVERY_REHEARSAL")
    return {"stage_count":len(EXPECTED),"snapshot_sha256":digest(report),
            "replay":"ALREADY_PUBLISHED","notification_rehearsal":rehearsal}

def dashboard():
    from unittest.mock import patch
    from streamlit.testing.v1 import AppTest
    from phase51a_auth import TOKEN
    with patch.dict(os.environ,{TOKEN:"ab"*32}):
        app=AppTest.from_file("app.py").run(timeout=60)
        require(not app.exception and not app.metric and len(app.button)==1,"AUTH_FAIL_CLOSED")
        app.text_input[0].set_value("ab"*32)
        app.button[0].click().run(timeout=60)
        require(not app.exception,"AUTH_LOGIN_FAILED")
        nav=[b for b in app.button if b.label=="Integrated intelligence (Phase 5.12)"]
        require(len(nav)==1,"INTEGRATED_ROUTE_MISSING")
        nav[0].click().run(timeout=60)
        require(not app.exception and len(app.tabs)==6,"DASHBOARD_FAILED")
        require(any(m.label=="Verified opportunities" and m.value=="0" for m in app.metric),"UNVERIFIED_OPPORTUNITIES")
        return {"authenticated_dashboard":True,"unauthenticated_dashboard_blocked":True,
                "tabs":[t.label for t in app.tabs]}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--evidence-dir",type=Path,required=True)
    parser.add_argument("--exit-code",type=int,required=True)
    args=parser.parse_args()
    folder=args.evidence_dir
    result={"phase":"5.13","mode":"HOSTED_DISPOSABLE_OFFLINE_ONLY","status":"BLOCKED",
            "production_ready":False,"commercial_ready":False,"live_enabled":False,
            "purchases_enabled":False,"provider_requests":0,"production_writes":0,"emails_sent":0,
            "authorized_spend_eur":0,"pending_production_gates":PENDING,
            "commit":os.getenv("GITHUB_SHA"),"run_id":os.getenv("GITHUB_RUN_ID")}
    try:
        environment(os.environ)
        result["regression"]=regression(folder/"tests.xml",(folder/"pytest.log").read_text(),args.exit_code)
        check_report(json.loads((folder/"core"/"phase51g-report.json").read_text()))
        result["core_storage_replay"]="PASS"
        result["integration"]=bundle(folder/"bundles",dt.datetime.now(dt.timezone.utc).date())
        result["dashboard"]=dashboard()
        result["status"]="OFFLINE_SYSTEM_ACCEPTANCE_PASSED"
    except Exception as exc:
        # Diagnostic labels only; never print connection strings or credential values.
        result["blocker"]=str(exc) if isinstance(exc, ValueError) else type(exc).__name__
    (folder/"phase513-report.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    return int(result["status"]!="OFFLINE_SYSTEM_ACCEPTANCE_PASSED")

if __name__=="__main__":
    raise SystemExit(main())
