"""Offline manufacturer discovery/matching adapter; fictional directory and quotes only."""
import argparse
import copy
import datetime as dt
import hashlib
import json
from decimal import Decimal as D, localcontext
from pathlib import Path
import re

from phase50e_supplier import GATES as LEGACY_GATES
from phase52_architecture import canonical, stamp
from phase55_competitor_gap import demo_inputs, NOW, START, END
from phase57_branding import build_brief
from phase58_economics import assess, demo_scenario, parse_case, _evaluate, LANDED, CHANNELS, number, qty

VERSION="5.9.1"
GATES=tuple(LEGACY_GATES)+("manufacturing_capability","own_brand_packaging","differentiation","quality_control","material_specification","testing_capability")
GATE_KINDS={
    "identity":"IDENTITY_RECORD","quotation":"QUOTE_RECORD","sample_inspection":"SAMPLE_REPORT",
    "product_safety":"SAFETY_REVIEW","labelling":"LABEL_REVIEW","ip_clearance":"IP_REVIEW",
    "listing_eligibility":"LISTING_REVIEW","regulatory_scope":"REGULATORY_REVIEW","payment_terms":"PAYMENT_RECORD",
    "manufacturing_capability":"CAPABILITY_RECORD","own_brand_packaging":"PACKAGING_RECORD",
    "differentiation":"DESIGN_REVIEW","quality_control":"QC_RECORD","material_specification":"MATERIAL_RECORD",
    "testing_capability":"TESTING_RECORD"}
QUOTE_FIELDS={"quote_id","supplier_id","source_ref","evidence_kind","channel","proposal_ids","issued_at","valid_until",
              "currency","landed_unit_costs_eur","supplier_fixed_costs_eur","sample_cost_eur","quantity","moq",
              "pack_multiple","lead_days","payment_terms","delivery_scope"}
FIXED_SUPPLIER=("setup_eur","design_eur","testing_eur")
SOURCE="FIXTURE_DIRECTORY_ONLY"
MAX_AGE=dt.timedelta(days=7)

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

def ident(v,prefix,maxlen=80):
    if not isinstance(v,str) or len(v)>maxlen or not re.fullmatch(re.escape(prefix)+r"[A-Z0-9][A-Z0-9:_-]*",v):
        raise ValueError("fixture identity")
    return v

def check_ref(v):
    return ident(v,"FIXTURE:",120)

def _date(value):
    return stamp(value)

def _period(issued,expiry,now):
    if issued is None or expiry is None: return "PENDING_DATES"
    a,b,t=map(_date,(issued,expiry,now))
    if a>t or b<=a: raise ValueError("invalid evidence chronology")
    return "STALE" if b<=t or t-a>MAX_AGE else "CURRENT_SYNTHETIC"

def _gate(record,gate,sid,proposal_ids,now):
    if record is None: return {"gate":gate,"status":"PENDING_EVIDENCE","source_ref":None,"evidence_digest":None}
    if not isinstance(record,dict) or set(record)!={"supplier_id","source_ref","kind","evidence_kind","value","observed_at","expires_at","proposal_ids"}:
        raise ValueError("gate contract")
    if record["supplier_id"]!=sid or record["kind"]!=GATE_KINDS[gate] or record["evidence_kind"]!="SIMULATED":
        raise ValueError("gate scope or source")
    check_ref(record["source_ref"])
    if not isinstance(record["proposal_ids"],list) or record["proposal_ids"]!=proposal_ids:
        raise ValueError("gate proposal scope")
    if record["value"] is not None and type(record["value"]) is not bool: raise ValueError("gate value")
    freshness=_period(record["observed_at"],record["expires_at"],now)
    # Negative evidence blocks even if stale; never silently ignore a recorded failure.
    status="FAILED" if record["value"] is False else "PENDING_EVIDENCE" if record["value"] is None or freshness!="CURRENT_SYNTHETIC" else "MET_SYNTHETIC"
    return {"gate":gate,"status":status,"freshness":freshness,"source_ref":record["source_ref"],
            "evidence_digest":digest(record),"observed_at":record["observed_at"],"expires_at":record["expires_at"]}

def _validate_quote(q,sid,proposal_ids,now):
    if not isinstance(q,dict) or set(q)!=QUOTE_FIELDS: raise ValueError("quote contract")
    ident(q["quote_id"],"SIM-Q-");check_ref(q["source_ref"])
    if q["supplier_id"]!=sid or q["evidence_kind"]!="SIMULATED" or q["currency"]!="EUR" or q["channel"] not in CHANNELS:
        raise ValueError("quote identity, scope or currency")
    if q["proposal_ids"]!=proposal_ids: raise ValueError("quote proposal scope")
    missing=[]; failures=[]
    freshness=_period(q["issued_at"],q["valid_until"],now)
    if freshness!="CURRENT_SYNTHETIC": missing.append("fresh_quote")
    for k in ("quantity","moq","pack_multiple","lead_days"):
        if q[k] is None: missing.append(k)
        else: qty(q[k],k)
    for k,fields in (("landed_unit_costs_eur",LANDED),("supplier_fixed_costs_eur",FIXED_SUPPLIER)):
        if not isinstance(q[k],dict) or set(q[k])!=set(fields): raise ValueError("quote price fields")
        for field,v in q[k].items():
            if v is None: missing.append(k+":"+field)
            else: number(v,field)
    if q["sample_cost_eur"] is None: missing.append("sample_cost_eur")
    else: number(q["sample_cost_eur"],"sample_cost_eur")
    if q["payment_terms"] is None: missing.append("payment_terms")
    elif q["payment_terms"] not in ("FIXTURE_FULL_PREPAYMENT","FIXTURE_DEPOSIT_BALANCE"): raise ValueError("payment terms")
    if q["delivery_scope"] is None: missing.append("delivery_scope")
    elif q["delivery_scope"]!="FIXTURE_FULL_LANDED_TO_DECLARED_CHANNEL": raise ValueError("delivery cost basis")
    if q["quantity"] is not None:
        if q["moq"] is not None and q["quantity"]<q["moq"]: failures.append("QUANTITY_BELOW_MOQ")
        if q["pack_multiple"] is not None and q["quantity"]%q["pack_multiple"]: failures.append("PACK_MULTIPLE_MISMATCH")
    return missing,failures,freshness

def _quote_finance(q,scenario,spend_limit):
    # Quote is an all-in replacement for the supplier-side landed/setup/design/
    # test costs: do not inherit Phase 5.8's hypothetical incremental costs.
    # Preserve channel fees, estimated demand/returns, FX, tax and other business costs.
    raw=copy.deepcopy(scenario["baseline_cases"]["PRIVATE_LABEL:"+q["channel"]])
    raw.update(q["landed_unit_costs_eur"])
    raw.update(q["supplier_fixed_costs_eur"])
    raw["setup_eur"]=str(number(q["supplier_fixed_costs_eur"]["setup_eur"],"setup")+number(q["sample_cost_eur"],"sample"))
    for k in ("quantity","moq","pack_multiple"): raw[k]=q[k]
    case=parse_case(raw)
    r=_evaluate("PRIVATE_LABEL:"+q["channel"],case,spend_limit,"SUPPLIER_QUOTE:"+q["quote_id"],q["proposal_ids"])
    r["cost_basis"]="REPLACED_SUPPLIER_LANDED_AND_FIXED_COSTS_PLUS_SAMPLE_ONCE;OTHER_CHANNEL_ASSUMPTIONS_UNCHANGED"
    r["quote_quantity"]=q["quantity"]
    r["baseline_quantity"]=scenario["baseline_cases"]["PRIVATE_LABEL:"+q["channel"]]["quantity"]
    r["quantity_comparable"]=r["quote_quantity"]==r["baseline_quantity"]
    return r

def match(products,rows,now,period_start,period_end,scenario,directory):
    with localcontext() as ctx:
        ctx.prec=40
        economics=assess(products,rows,now,period_start,period_end,scenario)
        if not isinstance(directory,dict) or set(directory)!={"evidence_kind","source","economics_sha256","marketplace","suppliers"}:
            raise ValueError("directory contract")
        if directory["evidence_kind"]!="SIMULATED" or directory["source"]!=SOURCE or directory["marketplace"]!="UK" or directory["economics_sha256"]!=digest(economics):
            raise ValueError("directory source or evidence binding")
        if not isinstance(directory["suppliers"],list) or len(directory["suppliers"])>100:
            raise ValueError("directory size")
        ids=sorted(p["proposal_id"] for p in economics["source_proposals"])
        spend_limit=number(scenario["budget_eur"],"budget")*(1-number(scenario["reserve_rate"],"reserve",upper=D("1")))
        report={"status":"OFFLINE_MANUFACTURER_MATCHING_READY","version":VERSION,
                "evidence_kind":"SIMULATED","marketplace":"UK","phase58_report_sha256":digest(economics),
                "directory_sha256":digest(directory),"directory_source":SOURCE,"source_proposals":economics["source_proposals"],
                "discovery_status":"FIXTURE_ONLY_NO_LIVE_DIRECTORY_ACCESS","legacy_sourcing_gates":list(LEGACY_GATES),
                "budget_eur":economics["budget_eur"],"protected_reserve_eur":economics["protected_reserve_eur"],
                "spending_limit_eur":economics["spending_limit_eur"],"suppliers":[],"research_priority":[],
                "commercial_supplier_selection":None,"actual_supplier_count":None,"actual_quotes":None,
                "comparison_complete":False,"blockers":economics["blockers"],
                "provider_requests":0,"production_writes":0,"authorized_spend_eur":0,"supplier_messages_sent":0,
                "rfqs_sent":0,"sample_orders":0,"orders_placed":0,"live_enabled":False,"production_ready":False,
                "commercial_eligible":False,"purchases_enabled":False,"manufacturing_authorized":False}
        seen=set(); quote_seen=set(); entity_seen=set(); evidence_seen={}
        for s in directory["suppliers"]:
            if not isinstance(s,dict) or set(s)!={"supplier_id","legal_name","registration_ref","country_code","evidence_kind","source_ref","proposal_ids","gates","capabilities","quotes"}:
                raise ValueError("supplier contract")
            sid=ident(s["supplier_id"],"SIM-MFR-")
            if sid in seen: raise ValueError("duplicate supplier")
            seen.add(sid)
            if s["evidence_kind"]!="SIMULATED" or s["proposal_ids"]!=ids: raise ValueError("supplier evidence kind or proposal scope")
            check_ref(s["source_ref"])
            pending_identity=False
            if s["legal_name"] is None: pending_identity=True
            elif not isinstance(s["legal_name"],str) or not re.fullmatch(r"Fictional Manufacturer [A-Z0-9 -]{1,60}",s["legal_name"]): raise ValueError("fictional supplier label")
            if s["registration_ref"] is None: pending_identity=True
            else:
                reg=ident(s["registration_ref"],"SIM-REG-")
                entity=(s["country_code"],reg)
                if entity in entity_seen: raise ValueError("duplicate legal entity")
                entity_seen.add(entity)
            if s["country_code"] is None: pending_identity=True
            elif not isinstance(s["country_code"],str) or not re.fullmatch("[A-Z]{2}",s["country_code"]): raise ValueError("country code")
            if not isinstance(s["gates"],dict) or not set(s["gates"])<=set(GATES): raise ValueError("gate set")
            g=[]
            for gate in GATES:
                raw=s["gates"].get(gate)
                a=_gate(raw,gate,sid,ids,now);g.append(a)
                if raw is not None:
                    ref=raw["source_ref"]; sha=digest(raw)
                    if ref in evidence_seen and evidence_seen[ref]!=sha: raise ValueError("conflicting evidence reference")
                    evidence_seen[ref]=sha
            pending=[x["gate"] for x in g if x["status"]=="PENDING_EVIDENCE"]
            rejected=[x["gate"] for x in g if x["status"]=="FAILED"]
            if pending_identity: pending.append("legal_identity_fields")
            if not isinstance(s["capabilities"],list) or len(s["capabilities"])>len(ids):
                raise ValueError("capability count")
            caps=[]; cap_ids=set()
            for cap in s["capabilities"]:
                if not isinstance(cap,dict) or set(cap)!={"proposal_id","supplier_id","source_ref","evidence_kind","status","process","material_scope","observed_at","expires_at"}:
                    raise ValueError("capability record")
                pid=cap["proposal_id"]
                if pid not in ids or pid in cap_ids or cap["supplier_id"]!=sid or cap["evidence_kind"]!="SIMULATED":
                    raise ValueError("capability identity or scope")
                cap_ids.add(pid)
                check_ref(cap["source_ref"])
                if cap["status"] is not None and type(cap["status"]) is not bool:
                    raise ValueError("capability status")
                for k in ("process","material_scope"):
                    if cap[k] is not None and (not isinstance(cap[k],str) or not re.fullmatch(r"FIXTURE [A-Za-z0-9 ,/.-]{1,120}",cap[k])):
                        raise ValueError("capability description")
                freshness=_period(cap["observed_at"],cap["expires_at"],now)
                sha=digest(cap);ref=cap["source_ref"]
                if ref in evidence_seen and evidence_seen[ref]!=sha: raise ValueError("conflicting capability reference")
                evidence_seen[ref]=sha
                if cap["status"] is False:
                    rejected.append("capability:"+pid)
                    status_cap="FAILED"
                elif cap["status"] is None or freshness!="CURRENT_SYNTHETIC" or not cap["process"] or not cap["material_scope"]:
                    pending.append("capability:"+pid)
                    status_cap="PENDING_EVIDENCE"
                else: status_cap="MET_SYNTHETIC"
                caps.append({"proposal_id":pid,"status":status_cap,"record":cap,"evidence_digest":sha})
            pending.extend("capability:"+p for p in ids if p not in cap_ids)
            if not isinstance(s["quotes"],list) or len(s["quotes"])>2: raise ValueError("quote count")
            qout=[]; channels=set()
            for q in s["quotes"]:
                missing,failures,freshness=_validate_quote(q,sid,ids,now)
                if q["quote_id"] in quote_seen or q["channel"] in channels: raise ValueError("duplicate quote/channel")
                quote_seen.add(q["quote_id"]);channels.add(q["channel"])
                ref=q["source_ref"]; sha=digest(q)
                if ref in evidence_seen and evidence_seen[ref]!=sha: raise ValueError("conflicting quote reference")
                evidence_seen[ref]=sha
                x={"quote_id":q["quote_id"],"channel":q["channel"],"quote_sha256":digest(q),"source_ref":q["source_ref"],
                   "quote_evidence":q,"freshness":freshness,"missing":missing,"failures":failures,"financial":None,
                   "commercial_eligible":False}
                if failures or rejected: x["status"]="REJECTED"
                elif economics["assessment_status"]=="PENDING_EVIDENCE": x["status"]="WITHHELD_UPSTREAM"
                elif missing or pending: x["status"]="PENDING_EVIDENCE"
                else:
                    f=_quote_finance(q,scenario,spend_limit); x["financial"]=f
                    if f["status"]!="SYNTHETIC_SCENARIO_ONLY": x["status"]="PENDING_OR_BLOCKED_ECONOMICS"
                    elif not f["reserve_protected_in_all_scenarios"] or not f["profitable_in_all_scenarios"]: x["status"]="SYNTHETIC_ECONOMICS_BLOCKED"
                    else: x["status"]="SYNTHETIC_RESEARCH_CANDIDATE"
                qout.append(x)
            for c in CHANNELS:
                if c not in channels: pending.append("quote:"+c)
            status=("REJECTED" if rejected else "WITHHELD_UPSTREAM" if economics["assessment_status"]=="PENDING_EVIDENCE" else
                    "SYNTHETIC_RESEARCH_CANDIDATE" if any(q["status"]=="SYNTHETIC_RESEARCH_CANDIDATE" for q in qout) else
                    "PENDING_EVIDENCE" if pending or any(q["status"] in ("PENDING_EVIDENCE","PENDING_OR_BLOCKED_ECONOMICS") for q in qout) else
                    "SYNTHETIC_ECONOMICS_BLOCKED" if any(q["status"]=="SYNTHETIC_ECONOMICS_BLOCKED" for q in qout) else "REJECTED")
            report["suppliers"].append({"supplier_id":sid,"identity":{"legal_name":s["legal_name"],"registration_ref":s["registration_ref"],"country_code":s["country_code"],"verified_live":False},
             "source_ref":s["source_ref"],"supplier_digest":digest(s),"proposal_ids":ids,"gates":g,"capabilities":sorted(caps,key=lambda x:x["proposal_id"]),"missing":sorted(pending),
             "failures":sorted(rejected),"quotes":sorted(qout,key=lambda x:x["channel"]),"status":status,
             "verified_manufacturer":False,"commercial_eligible":False})
        report["suppliers"].sort(key=lambda s:s["supplier_id"])
        # Research order is conditional on complete synthetic gate/quote evidence
        # and robust hypothetical economics; never a commercial supplier choice.
        selected=[(s,q) for s in report["suppliers"] for q in s["quotes"] if q["status"]=="SYNTHETIC_RESEARCH_CANDIDATE"]
        selected.sort(key=lambda t:(-D(t[1]["financial"]["scenarios"][-1]["cycle_profit_before_income_tax_eur"]),t[0]["supplier_id"],t[1]["channel"]))
        report["research_priority"]=[{"supplier_id":s["supplier_id"],"quote_id":q["quote_id"],"channel":q["channel"],
                                       "basis":"SYNTHETIC_STRESS_PROFIT_ONLY;NO_COMMERCIAL_SELECTION"} for s,q in selected]
        report["next_actions"]=["Obtain authorized directory/provider access and real identities","Verify manufacturer capability and jurisdiction-specific requirements",
          "Verify complete, current quotations and delivery/payment scope","Obtain owner approval before enquiries, samples or orders",
          "Independently inspect samples and complete IP/safety/compliance checks","Recalculate economics from validated real costs and demand"]
        return report

def demo_directory(economics):
    ids=sorted(p["proposal_id"] for p in economics["source_proposals"])
    suppliers=[]
    for label in ("A","B","C"):
        sid="SIM-MFR-"+label
        gates={g:{"supplier_id":sid,"source_ref":"FIXTURE:"+label+":"+g.upper(),"kind":GATE_KINDS[g],
                  "evidence_kind":"SIMULATED","value":True,"observed_at":"2026-12-15T00:00:00Z",
                  "expires_at":"2026-12-22T00:00:00Z","proposal_ids":ids} for g in GATES}
        if label=="B": gates["sample_inspection"]=None;gates["ip_clearance"]=None
        if label=="C": gates["manufacturing_capability"]["value"]=False
        quotes=[]
        for c in CHANNELS:
            quotes.append({"quote_id":"SIM-Q-"+label+"-"+c,"supplier_id":sid,"source_ref":"FIXTURE:QUOTE:"+label+":"+c,
              "evidence_kind":"SIMULATED","channel":c,"proposal_ids":ids,"issued_at":"2026-12-15T00:00:00Z",
              "valid_until":"2026-12-22T00:00:00Z","currency":"EUR",
              "landed_unit_costs_eur":dict(zip(LANDED,("2.30","0.20","0.10","0.15","0.20","0.30"))),
              "supplier_fixed_costs_eur":{"setup_eur":"15","design_eur":"20","testing_eur":"25"},"sample_cost_eur":"10",
              "quantity":40,"moq":80 if label=="C" else 30,"pack_multiple":5,"lead_days":21,
              "payment_terms":"FIXTURE_FULL_PREPAYMENT","delivery_scope":"FIXTURE_FULL_LANDED_TO_DECLARED_CHANNEL"})
        caps=[{"proposal_id":pid,"supplier_id":sid,"source_ref":"FIXTURE:CAP:"+label+":"+str(i),
               "evidence_kind":"SIMULATED","status":label!="C","process":"FIXTURE concept development and prototype process",
               "material_scope":"FIXTURE material selection subject to intended use and qualified review",
               "observed_at":"2026-12-15T00:00:00Z","expires_at":"2026-12-22T00:00:00Z"} for i,pid in enumerate(ids)]
        suppliers.append({"supplier_id":sid,"legal_name":"Fictional Manufacturer "+label,"registration_ref":"SIM-REG-"+label,
          "country_code":"GB","evidence_kind":"SIMULATED","source_ref":"FIXTURE:DIRECTORY:"+label,"proposal_ids":ids,"gates":gates,"capabilities":caps,"quotes":quotes})
    return {"evidence_kind":"SIMULATED","source":SOURCE,"economics_sha256":digest(economics),"marketplace":"UK","suppliers":suppliers}

def demo():
    products,rows=demo_inputs()
    scenario=demo_scenario(build_brief(products,rows,NOW,START,END))
    e=assess(products,rows,NOW,START,END,scenario)
    r=match(products,rows,NOW,START,END,scenario,demo_directory(e))
    assert [s["status"] for s in r["suppliers"]]==["SYNTHETIC_ECONOMICS_BLOCKED","PENDING_EVIDENCE","REJECTED"]
    return r

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",required=True)
    a=p.parse_args()
    Path(a.output).write_text(json.dumps(demo(),indent=2,allow_nan=False)+"\n")
    print("OFFLINE_MANUFACTURER_MATCHING_READY")
