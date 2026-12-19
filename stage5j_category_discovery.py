"""Offline-only UK provider-native discovery rehearsal, with no network or DB."""
import argparse
import copy
import json
from dataclasses import dataclass
from pathlib import Path
from collections import Counter

from stage5b_uk_categories import normalized, INGESTIBLE_WORDS, RISK_WORDS
from stage5c_uk_mapping import parse, node_map, ROOT_NAMES, CONFLICT_IDS, MAX_DEPTH
from stage5f_diagnostics import SyntheticResponse, _decode, HTTP_CODES, _safe_error

LIVE_RELEASED = False
# Internal policy, NOT claimed provider names or category IDs.
# The proposed term, allowed exact labels, and required immediate-parent labels.
RULES = {
    "cleaning_brush": ("brushes", ("Brushes","Cleaning Brushes"), ("Cleaning Tools",)),
    "drawer_organiser": ("drawer organisers", ("Drawer Organisers","Drawer Organizers"), ("Clothing & Wardrobe Storage",)),
    "storage_basket": ("baskets", ("Baskets","Storage Baskets"), ("Baskets & Bins",)),
    "nonfood_storage_box": ("storage boxes", ("Storage Boxes & Chests","Storage Boxes"), ("Baskets & Bins",)),
    "wardrobe_divider": ("shelf dividers", ("Shelf Dividers","Wardrobe Dividers"), ("Clothing & Wardrobe Storage",)),
}
MAX_SEARCH_RESULTS = 50
MAX_PER_FAMILY = 2
MAX_BATCH = 10

@dataclass(frozen=True, repr=False)
class Candidate:
    family: str
    ident: int
    name: str
    parent: int

def search_plan():
    return [{"family":family, "endpoint":"/search",
             "params":{"domain":2,"type":"category","term":rule[0]}}
            for family,rule in RULES.items()]

def envelope(response):
    """Reuse bounded decoding and strict 5C parser; safe fixed errors only."""
    if not isinstance(response,SyntheticResponse): return None,"INVALID_SYNTHETIC_INPUT"
    if response.transport_failure is not None: return None,"TRANSPORT_UNCERTAIN"
    if type(response.status) is not int: return None,"INVALID_HTTP_STATUS"
    if response.status!=200: return None,HTTP_CODES.get(response.status,"HTTP_OTHER_NON_SUCCESS")
    raw,reason=_decode(response)
    if raw is None: return None,reason
    try:
        doc=parse(raw)
        balance=doc.get("tokensLeft")
        if type(balance) is not int or balance<0: return None,"BALANCE_UNKNOWN_OR_NEGATIVE"
        cats=node_map(doc.get("categories"))
        return (doc,cats),"ENVELOPE_ACCEPTED"
    except Exception as exc:
        return None,_safe_error(exc)

def safe_label(name):
    try:
        label=normalized(name)
        return bool(label) and not (INGESTIBLE_WORDS.search(label) or RISK_WORDS.search(label))
    except ValueError:
        return False

def discover(family,response):
    """In-memory candidate selection. Returns no payload beyond minimal candidate fields."""
    if family not in RULES: return (),"UNKNOWN_FAMILY"
    data,reason=envelope(response)
    if data is None: return (),reason
    _,cats=data
    if len(cats)>MAX_SEARCH_RESULTS: return (),"SEARCH_RESULT_LIMIT_EXCEEDED"
    if len(cats)==MAX_SEARCH_RESULTS: return (),"SEARCH_SATURATED_REVIEW"
    candidates=[]
    for cid,n in sorted(cats.items()):
        if (cid not in CONFLICT_IDS and n["name"] in RULES[family][1] and
            n["isBrowseNode"] and n["parent"]!=0 and n["children"] in (None,[]) and safe_label(n["name"])):
            candidates.append(Candidate(family,cid,n["name"],n["parent"]))
    if not candidates: return (),"NO_ELIGIBLE_SEARCH_MATCH"
    if len(candidates)>MAX_PER_FAMILY: return (),"TOO_MANY_MATCHES_REVIEW"
    return tuple(candidates),"PARENT_LOOKUP_REQUIRED"

def path_reason(candidate,cats,parents):
    n=cats.get(candidate.ident)
    if n is None: return "LOOKUP_CATEGORY_MISSING"
    if n["name"]!=candidate.name or n["parent"]!=candidate.parent:
        return "SEARCH_LOOKUP_IDENTITY_CHANGED"
    if not n["isBrowseNode"] or n["children"] not in (None,[]):
        return "LOOKUP_NOT_LEAF_BROWSE"
    parent=parents.get(n["parent"])
    if parent is None: return "MISSING_ANCESTOR"
    if parent["name"] not in RULES[candidate.family][2]: return "PARENT_LABEL_MISMATCH"
    nodes={**parents,**cats}
    seen=set()
    cid=candidate.ident
    while True:
        if cid in seen or len(seen)>=MAX_DEPTH: return "INVALID_PARENT_CHAIN"
        seen.add(cid)
        entry=nodes.get(cid)
        if entry is None: return "MISSING_ANCESTOR"
        if cid in CONFLICT_IDS or not entry["isBrowseNode"] or not safe_label(entry["name"]):
            return "ANCESTOR_POLICY_REJECTED"
        up=entry["parent"]
        if up==0:
            return "STRUCTURAL_MATCH_REVIEW_ONLY" if entry["name"] in ROOT_NAMES else "ROOT_LABEL_MISMATCH"
        if up not in parents: return "MISSING_ANCESTOR"
        if cid not in (parents[up]["children"] or []): return "PARENT_CHILD_LINK_MISMATCH"
        cid=up

def assemble(search_responses):
    """Assemble candidates solely from five fixed searches, never public lead IDs."""
    results={}; by_family={}
    if type(search_responses) is not dict or set(search_responses)-set(RULES):
        return {}, {f:"INVALID_SEARCH_PLAN" for f in RULES}
    for family in RULES:
        if family not in search_responses:
            results[family]="SEARCH_NOT_SUPPLIED";continue
        candidates,reason=discover(family,search_responses[family])
        results[family]=reason
        if candidates: by_family[family]=candidates
    counts=Counter(c.ident for cs in by_family.values() for c in cs)
    for family,cs in list(by_family.items()):
        if any(counts[c.ident]!=1 for c in cs):
            results[family]="CROSS_FAMILY_ID_CONFLICT"
            del by_family[family]
    return by_family,results

def _assess_in_memory(search_responses, lookup_response):
    """Return sanitized report plus provisional in-memory matches, never approvals."""
    by_family,results=assemble(search_responses)
    requested={c.ident for cs in by_family.values() for c in cs}
    if not requested:
        return {"families":results,"lookup_status":"NO_LOOKUP_REQUIRED","planned_lookup_ids":0}, {}
    if len(requested)>MAX_BATCH:
        return {"families":{f:"BATCH_LIMIT_EXCEEDED" if f in by_family else s for f,s in results.items()},
                "lookup_status":"BATCH_LIMIT_EXCEEDED","planned_lookup_ids":0}, {}
    data,reason=envelope(lookup_response)
    if data is not None:
        doc,cats=data
        try:
            parents=node_map(doc.get("categoryParents"))
            if set(cats)-requested: reason="UNEXPECTED_CATEGORY"
            elif set(cats)&set(parents) or requested&set(parents): reason="OVERLAPPING_CATEGORY_MAPS"
            else: reason="LOOKUP_ENVELOPE_ACCEPTED"
        except Exception as exc:
            reason=_safe_error(exc)
    if reason!="LOOKUP_ENVELOPE_ACCEPTED":
        for f in by_family: results[f]="LOOKUP_RESPONSE_HELD"
        return {"families":results,"lookup_status":reason,"planned_lookup_ids":len(requested)}, {}
    selected={}
    for f,cs in by_family.items():
        statuses=[path_reason(c,cats,parents) for c in cs]
        # A second incomplete/inconsistent path remains unresolved. Only
        # an explicit policy disqualification can narrow the options.
        if len(cs)==1:
            results[f]=statuses[0]
        elif statuses.count("STRUCTURAL_MATCH_REVIEW_ONLY")==1 and all(
            status in {"STRUCTURAL_MATCH_REVIEW_ONLY","PARENT_LABEL_MISMATCH",
                       "ROOT_LABEL_MISMATCH","ANCESTOR_POLICY_REJECTED","LOOKUP_NOT_LEAF_BROWSE"}
            for status in statuses):
            results[f]="STRUCTURAL_MATCH_REVIEW_ONLY"
        else:
            results[f]="MULTIPLE_CANDIDATES_REVIEW"
        if results[f]=="STRUCTURAL_MATCH_REVIEW_ONLY":
            selected[f]=cs[statuses.index("STRUCTURAL_MATCH_REVIEW_ONLY")]
    return {"families":results,"lookup_status":reason,"planned_lookup_ids":len(requested)}, selected

def assess(search_responses, lookup_response):
    """Only fixed family/status codes; no provider IDs or private payloads."""
    summary,_=_assess_in_memory(search_responses,lookup_response)
    return summary

def lookup_plan(search_responses):
    """Future request params, in memory only. No transport or API credentials."""
    groups,_=assemble(search_responses)
    ids=sorted(c.ident for cs in groups.values() for c in cs)
    if not ids: return None
    if len(ids)>MAX_BATCH: raise ValueError("BATCH_LIMIT_EXCEEDED")
    return {"endpoint":"/category","params":{"domain":2,"category":",".join(map(str,ids)),"parents":1}}

def fixtures():
    # Entirely invented IDs and topology, deliberately independent of 5C leads.
    def node(cid,name,parent,children):
        return {"catId":cid,"domainId":2,"name":name,"parent":parent,"children":children,"isBrowseNode":True}
    cats={};parents={}; searches={}
    root=999001
    for i,(family,rule) in enumerate(RULES.items(),start=1):
        cid=999100+i;pid=999200+i
        cats[str(cid)]=node(cid,rule[1][0],pid,[])
        parents[str(pid)]=node(pid,rule[2][0],root,[cid])
        searches[family]={"tokensConsumed":1,"tokensLeft":100,"categories":{str(cid):copy.deepcopy(cats[str(cid)])}}
    parents[str(root)]=node(root,"Home & Kitchen",0,[int(x) for x in parents])
    lookup={"tokensConsumed":1,"tokensLeft":95,"categories":cats,"categoryParents":parents}
    return searches,lookup

def response(doc):
    return SyntheticResponse(body=json.dumps(doc).encode())

def report():
    searches,lookup=fixtures()
    s={f:response(d) for f,d in searches.items()}
    partial=copy.deepcopy(lookup);partial["categories"].pop("999101")
    wrong=copy.deepcopy(lookup);wrong["categoryParents"]["999201"]["name"]="Food"
    none={f:response({"tokensConsumed":1,"tokensLeft":100,"categories":{}}) for f in RULES}
    cases={"all_match":assess(s,response(lookup)),
           "partial":assess(s,response(partial)),
           "unsafe_ancestor":assess(s,response(wrong)),
           "no_matches":assess(none,None)}
    assert all(v=="STRUCTURAL_MATCH_REVIEW_ONLY" for v in cases["all_match"]["families"].values())
    assert cases["partial"]["families"]["cleaning_brush"]=="LOOKUP_CATEGORY_MISSING"
    assert cases["partial"]["families"]["drawer_organiser"]=="STRUCTURAL_MATCH_REVIEW_ONLY"
    assert cases["no_matches"]["lookup_status"]=="NO_LOOKUP_REQUIRED"
    return {"stage":"5J","status":"OFFLINE_NATIVE_DISCOVERY_READY_LIVE_NOT_AUTHORIZED",
            "evidence_kind":"SYNTHETIC_ONLY","plan":search_plan(),
            "planned_max_search_requests":len(RULES),"planned_max_batch_requests":1,
            "planned_max_tokens":len(RULES)+1,"cases":cases,
            "provider_requests":0,"paid_calls":0,"production_database_writes":0,
            "prior_attempt_reset":False,"live_enabled":False,"production_ready":False,
            "category_registration_enabled":False,"commercial_research_enabled":False,
            "purchases_enabled":False,"verified_provider_category_ids":[],
            "product_non_ingestion_verified":False,"independent_root_corroboration":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    a=parser.parse_args()
    r=report()
    a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
    print(r["status"])

if __name__=="__main__": main()
