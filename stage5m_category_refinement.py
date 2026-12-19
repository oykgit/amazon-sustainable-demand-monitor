"""Stage 5M: offline-only bounded category precision and complete-path assessment."""
import argparse
import copy
import json
from collections import Counter
from pathlib import Path

from stage5c_uk_mapping import CONFLICT_IDS, MAX_DEPTH, ROOT_NAMES, node_map
from stage5j_category_discovery import Candidate, RULES, envelope, safe_label, response

LIVE_RELEASED = False
# Internal proposals, not verified marketplace labels. Rank fixed before any response.
TERMS = {
    "cleaning_brush": "cleaning brushes",
    "drawer_organiser": "drawer organisers",
    "storage_basket": "storage baskets",
}
DEFERRED = ("nonfood_storage_box", "wardrobe_divider")
MAX_RESULTS = 50
MAX_PER_FAMILY = 5
MAX_BATCH = 10
MAX_REQUESTS = len(TERMS) + 1
MATCH = "STRUCTURAL_MATCH_REVIEW_ONLY"
# Only complete, validated alternate paths can disqualify an ambiguous candidate.
DISQUALIFY = frozenset({"PARENT_LABEL_MISMATCH", "ROOT_LABEL_MISMATCH", "ANCESTOR_POLICY_REJECTED", "LOOKUP_NOT_LEAF_BROWSE"})

def search_plan():
    return [{"family":f,"endpoint":"/search","params":{"domain":2,"type":"category","term":term}}
            for f,term in TERMS.items()]

def _select(family, r):
    data,reason=envelope(r)
    if data is None: return (),reason
    _,cats=data
    candidates=tuple(Candidate(family,cid,n["name"],n["parent"]) for cid,n in sorted(cats.items())
                     if cid not in CONFLICT_IDS and n["name"] in RULES[family][1]
                     and n["isBrowseNode"] and n["parent"]!=0 and n["children"] in (None,[])
                     and safe_label(n["name"]))
    # Retain candidate identities internally for cross-family conflict detection,
    # even when a group is held. Never take a truncated subset.
    if len(cats)>MAX_RESULTS:return candidates,"SEARCH_RESULT_LIMIT_EXCEEDED"
    if len(cats)==MAX_RESULTS:return candidates,"SEARCH_SATURATED_REVIEW"
    if not candidates:return (),"NO_ELIGIBLE_SEARCH_MATCH"
    if len(candidates)>MAX_PER_FAMILY:return candidates,"TOO_MANY_MATCHES_REVIEW"
    return candidates,"PARENT_LOOKUP_REQUIRED"

def assemble(searches):
    results={f:"ROOT_POLICY_REVIEW_DEFERRED" for f in DEFERRED}
    if type(searches) is not dict or set(searches)!=set(TERMS):
        return {}, {**results,**{f:"INVALID_OR_INCOMPLETE_SEARCH_PLAN" for f in TERMS}}
    groups={}
    for f in TERMS:
        candidates,code=_select(f,searches[f]);groups[f]=candidates;results[f]=code
    # Compare against every returned eligible identity, not merely the groups
    # that fit the budget. A contradictory same-ID result is always held.
    counts=Counter(c.ident for cs in groups.values() for c in cs)
    remaining=MAX_BATCH;selected={}
    for f in TERMS:
        cs=groups[f]
        if any(counts[c.ident]>1 for c in cs):
            results[f]="CROSS_FAMILY_ID_CONFLICT";continue
        if results[f]!="PARENT_LOOKUP_REQUIRED":continue
        if len(cs)>remaining:
            results[f]="BATCH_CAPACITY_REVIEW";continue
        selected[f]=cs;remaining-=len(cs)
    return selected,results

def lookup_plan(searches):
    groups,_=assemble(searches)
    ids=sorted(c.ident for cs in groups.values() for c in cs)
    return None if not ids else {"endpoint":"/category","params":{"domain":2,"category":",".join(map(str,ids)),"parents":1}}

def _path_reason(c,cats,parents):
    n=cats.get(c.ident)
    if n is None:return "LOOKUP_CATEGORY_MISSING"
    if n["name"]!=c.name or n["parent"]!=c.parent:return "SEARCH_LOOKUP_IDENTITY_CHANGED"
    # Structural failures outrank taxonomy exclusions. Never let a label
    # mismatch hide missing ancestry or an inconsistent graph.
    nodes={**parents,**cats};seen=set();cursor=c.ident;unsafe=False
    while True:
        if cursor in seen or len(seen)>=MAX_DEPTH:return "INVALID_PARENT_CHAIN"
        seen.add(cursor);entry=nodes.get(cursor)
        if entry is None:return "MISSING_ANCESTOR"
        if cursor in CONFLICT_IDS or not entry["isBrowseNode"] or not safe_label(entry["name"]):unsafe=True
        up=entry["parent"]
        if up==0:
            root=entry;break
        if up not in parents:return "MISSING_ANCESTOR"
        if cursor not in (parents[up]["children"] or []):return "PARENT_CHILD_LINK_MISMATCH"
        cursor=up
    if not n["isBrowseNode"] or n["children"] not in (None,[]):return "LOOKUP_NOT_LEAF_BROWSE"
    if unsafe:return "ANCESTOR_POLICY_REJECTED"
    if parents[n["parent"]]["name"] not in RULES[c.family][2]:return "PARENT_LABEL_MISMATCH"
    if root["name"] not in ROOT_NAMES:return "ROOT_LABEL_MISMATCH"
    return MATCH

def _assess_in_memory(searches,lookup):
    """Private internal result for future separately authorized adapters."""
    groups,results=assemble(searches)
    requested={c.ident for cs in groups.values() for c in cs}
    if not requested:
        return {"families":results,"planned_lookup_ids":0,"lookup_status":"NO_LOOKUP_REQUIRED"},{}
    data,reason=envelope(lookup)
    if data is not None:
        doc,cats=data
        try:
            parents=node_map(doc.get("categoryParents"))
            if set(cats)-requested:reason="UNEXPECTED_CATEGORY"
            elif set(cats)&set(parents) or requested&set(parents):reason="OVERLAPPING_CATEGORY_MAPS"
            else:reason="LOOKUP_ENVELOPE_ACCEPTED"
        except (ValueError,TypeError,KeyError):reason="INVALID_ANCESTOR_MAP"
    selected={}
    if reason!="LOOKUP_ENVELOPE_ACCEPTED":
        for f in groups:results[f]="LOOKUP_RESPONSE_HELD"
    else:
        for f,cs in groups.items():
            codes=[_path_reason(c,cats,parents) for c in cs]
            if len(codes)==1:results[f]=codes[0]
            elif codes.count(MATCH)==1 and all(v==MATCH or v in DISQUALIFY for v in codes):
                results[f]=MATCH
            else:results[f]="MULTIPLE_CANDIDATES_REVIEW"
            if results[f]==MATCH:selected[f]=cs[codes.index(MATCH)]
    return {"families":results,"planned_lookup_ids":len(requested),"lookup_status":reason},selected

def assess(searches,lookup):
    """Emit only internal family and fixed outcome codes, not provider labels/IDs."""
    summary,_=_assess_in_memory(searches,lookup)
    return summary

def fixtures():
    # Entirely invented IDs and topology. Not provider data.
    def node(cid,name,parent,children):
        return {"catId":cid,"domainId":2,"name":name,"parent":parent,"children":children,"isBrowseNode":True}
    searches={};cats={};parents={};root=992001;other=992002
    good_parents=[];other_parents=[]
    for i,f in enumerate(TERMS,1):
        cs={}
        for j in range(3): # one authorized path and two complete alternatives
            cid=992100+i*10+j;pid=992200+i*10+j
            cs[str(cid)]=node(cid,RULES[f][1][0],pid,[])
            cats[str(cid)]=copy.deepcopy(cs[str(cid)])
            target=root if j==0 else other
            parents[str(pid)]=node(pid,RULES[f][2][0],target,[cid])
            (good_parents if j==0 else other_parents).append(pid)
        searches[f]={"tokensConsumed":1,"tokensLeft":100,"categories":cs}
    parents[str(root)]=node(root,"Home & Kitchen",0,good_parents)
    parents[str(other)]=node(other,"Synthetic Other Department",0,other_parents)
    return searches,{"tokensConsumed":1,"tokensLeft":97,"categories":cats,"categoryParents":parents}

def report():
    s,b=fixtures();searches={f:response(d) for f,d in s.items()}
    complete=assess(searches,response(b))
    incomplete=copy.deepcopy(b);incomplete["categories"].pop("992111")
    partial=assess(searches,response(incomplete))
    all_wrong=copy.deepcopy(b);all_wrong["categoryParents"]["992001"]["name"]="Synthetic Different Department"
    held=assess(searches,response(all_wrong))
    assert all(complete["families"][f]==MATCH for f in TERMS)
    assert partial["families"]["cleaning_brush"]=="MULTIPLE_CANDIDATES_REVIEW"
    assert all(held["families"][f]!=MATCH for f in TERMS)
    return {"stage":"5M","status":"OFFLINE_CATEGORY_REFINEMENT_READY_NOT_AUTHORIZED",
            "evidence_kind":"SYNTHETIC_ONLY","plan":search_plan(),
            "planned_max_search_requests":len(TERMS),"planned_max_batch_requests":1,
            "planned_max_tokens":MAX_REQUESTS,"max_candidates_per_family":MAX_PER_FAMILY,
            "max_batch_ids":MAX_BATCH,"cases":{"complete":complete,"incomplete":partial,"root_mismatch":held},
            "deferred_families":list(DEFERRED),"provider_requests":0,"paid_calls":0,
            "production_database_writes":0,"prior_attempt_reset":False,
            "live_enabled":False,"production_ready":False,"category_registration_enabled":False,
            "commercial_research_enabled":False,"purchases_enabled":False,
            "verified_provider_category_ids":[],"product_non_ingestion_verified":False,
            "independent_root_corroboration":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    a=parser.parse_args()
    r=report();a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
    print(r["status"])

if __name__=="__main__":main()
