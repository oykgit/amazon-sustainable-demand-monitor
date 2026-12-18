"""Offline-only UK category mapping validator. No network, DB or live release."""
import argparse
import hashlib
import json
from pathlib import Path
from stage5b_uk_categories import PROPOSED_FAMILIES, registry as prior_registry

# Public third-party leads, NOT provider-confirmed category identities.
# Values: policy family, exact node label, immediate parent ID, public source.
LEADS = {
    405254031: ("cleaning_brush", "Brushes", 3576361031, "https://www.commercedna.com/amazon.co.uk/browseNodeLookup/3576361031.html"),
    3313458031: ("drawer_organiser", "Drawer Organisers", 3313455031, "https://www.commercedna.com/amazon.co.uk/browseNodeLookup/3313458031.html"),
    3028517031: ("storage_basket", "Baskets", 3313445031, "https://in.commercedna.com/amazon.co.uk/browseNodeLookup/3313445031.html"),
    3313450031: ("nonfood_storage_box", "Storage Boxes & Chests", 3313445031, "https://in.commercedna.com/amazon.co.uk/browseNodeLookup/3313445031.html"),
    3313472031: ("wardrobe_divider", "Shelf Dividers", 3313455031, "https://www.commercedna.com/amazon.co.uk/browseNodeLookup/3313455031.html"),
}
CONFLICT_IDS = {560800: "PUBLIC_DIRECTORY_CONFLICT_OFFICE_AND_ELECTRONICS"}
MAX_BYTES = 2_000_000
MAX_ID = 2**63 - 2
PARENT_NAMES = {3576361031:"Cleaning Tools", 3313455031:"Clothing & Wardrobe Storage",
                3313445031:"Baskets & Bins"}
# Root ID must come from the provider root list, not a hardcoded public directory.
ROOT_NAMES = {"Home & Kitchen", "Kitchen & Home"}
MAX_DEPTH = 20

def strict_id(v, allow_zero=False):
    return type(v) is int and (0 if allow_zero else 1) <= v <= MAX_ID

def unique_object(pairs):
    obj = {}
    for k,v in pairs:
        if k in obj: raise ValueError("DUPLICATE_JSON_KEY")
        obj[k] = v
    return obj

def parse(raw):
    if type(raw) is not bytes or len(raw)>MAX_BYTES:
        raise ValueError("INVALID_RESPONSE_SIZE")
    doc=json.loads(raw, object_pairs_hook=unique_object,
                   parse_constant=lambda x: (_ for _ in ()).throw(ValueError("NONFINITE_JSON")))
    if not isinstance(doc,dict) or doc.get("error") is not None:
        raise ValueError("INVALID_RESPONSE")
    if type(doc.get("tokensConsumed")) is not int or not 0 <= doc["tokensConsumed"] <= 1:
        raise ValueError("TOKEN_ACCOUNTING_UNEXPECTED")
    return doc

def node_map(value):
    if not isinstance(value,dict) or len(value)>2000:
        raise ValueError("INVALID_CATEGORY_MAP")
    out={}
    for key,node in value.items():
        if not isinstance(node,dict) or not strict_id(node.get("catId")) or key!=str(node["catId"]):
            raise ValueError("INVALID_CATEGORY_IDENTITY")
        if type(node.get("domainId")) is not int or node["domainId"]!=2:
            raise ValueError("WRONG_MARKET")
        if not strict_id(node.get("parent"), True):
            raise ValueError("INVALID_PARENT")
        if not isinstance(node.get("name"),str) or not node["name"].strip() or len(node["name"])>200:
            raise ValueError("INVALID_NAME")
        if type(node.get("isBrowseNode")) is not bool:
            raise ValueError("INVALID_BROWSE_FLAG")
        children=node.get("children")
        if "children" not in node or (children is not None and
            (not isinstance(children,list) or any(not strict_id(v) for v in children) or len(set(children))!=len(children))):
            raise ValueError("INVALID_CHILDREN")
        out[node["catId"]] = node
    return out

def validate(root_raw, lookup_raw):
    """Check structure only. Data source is unauthenticated in this release."""
    result = {"status":"HOLD", "reason":None, "structural_matches":[], "withheld":[],
              "verified_provider_category_ids":[], "approved_for_live_research":[],
              "provider_origin_authenticated":False, "live_enabled":False,
              "purchases_enabled":False, "production_database_writes":0, "paid_calls":0}
    try:
        root_doc, lookup_doc = parse(root_raw), parse(lookup_raw)
        roots=node_map(root_doc.get("categories"))
        if not roots or any(n["parent"]!=0 for n in roots.values()):
            raise ValueError("INVALID_ROOT_LIST")
        cats=node_map(lookup_doc.get("categories"))
        parents=node_map(lookup_doc.get("categoryParents"))
        if set(cats)-set(LEADS):
            raise ValueError("UNREQUESTED_CATEGORY")
        if set(cats)&set(parents):
            raise ValueError("OVERLAPPING_CATEGORY_MAPS")
        nodes={**parents,**cats}
    except (ValueError,TypeError,UnicodeError,RecursionError) as err:
        result["reason"]="INVALID_OR_UNEXPECTED_RESPONSE"
        return result
    result["response_sha256"]=[hashlib.sha256(x).hexdigest() for x in (root_raw,lookup_raw)]
    for cid,(family,label,expected_parent,_) in LEADS.items():
        try:
            n=cats[cid]
            if n["name"]!=label or n["parent"]!=expected_parent or n["isBrowseNode"] is not True:
                raise ValueError("NODE_LABEL_PARENT_OR_BROWSE_MISMATCH")
            if n["children"] not in (None,[]):
                raise ValueError("NONLEAF_REVIEW_REQUIRED")
            seen=set()
            chain=[]
            cursor=cid
            while cursor:
                if cursor in seen or len(chain)>=MAX_DEPTH:
                    raise ValueError("INVALID_PARENT_CHAIN")
                seen.add(cursor); entry=nodes[cursor]; chain.append(cursor)
                if not entry["isBrowseNode"] or cursor in CONFLICT_IDS:
                    raise ValueError("UNAPPROVED_ANCESTOR")
                if cursor in PARENT_NAMES and entry["name"]!=PARENT_NAMES[cursor]:
                    raise ValueError("PARENT_LABEL_MISMATCH")
                up=entry["parent"]
                if up and cursor not in (nodes[up]["children"] or []):
                    raise ValueError("PARENT_CHILD_LINK_MISMATCH")
                cursor=up
            root=roots[chain[-1]]
            if root["name"] not in ROOT_NAMES or root["name"]!=nodes[chain[-1]]["name"] or not root["isBrowseNode"]:
                raise ValueError("ROOT_MISMATCH")
            if len(chain)>1 and chain[-2] not in (root["children"] or []):
                raise ValueError("ROOT_CHILD_LINK_MISMATCH")
            result["structural_matches"].append({"category_id":cid,"family":family,
                "root_id":chain[-1],"path":chain,"status":"STRUCTURAL_MATCH_ONLY",
                "future_finder_filter":"categories_include"})
        except KeyError:
            result["withheld"].append({"category_id":cid,"reason":"MISSING_NODE_OR_ANCESTOR"})
        except ValueError as err:
            result["withheld"].append({"category_id":cid,"reason":str(err)})
    result["status"]="OFFLINE_MAPPING_STRUCTURE_READY" if len(result["structural_matches"])==len(LEADS) else "HOLD"
    result["reason"]="UNAUTHENTICATED_OFFLINE_INPUT"
    return result

def proposed_registry():
    mapped={v[0] for v in LEADS.values()}
    all_families={f for fs in PROPOSED_FAMILIES.values() for f in fs}
    assert mapped<=all_families
    assert prior_registry()["approved_for_live_research"]==[]
    return {"market":"UK","domain":2,"policy_version":"5C.1",
            "candidate_nodes":[{"id":cid,"family":v[0],"label":v[1],"expected_parent":v[2],
                    "source":v[3],"source_grade":"THIRD_PARTY_LEAD","accessed":"2026-12-18",
                    "status":"UNVERIFIED","scope":"product-level classification required"} for cid,v in LEADS.items()],
            "unmapped_families":sorted(all_families-mapped),
            "blocked_conflicting_ids":CONFLICT_IDS,
            "verified_provider_category_ids":[],"approved_for_live_research":[],
            "provider_registration_enabled":False,"live_enabled":False,
            "planned_lookup":{"endpoint":"/category","domain":2,"requests":[
                {"category":"0","parents":0},
                {"category":",".join(str(x) for x in LEADS),"parents":1}],
                "documented_total_tokens":2,"authorized_requests":0},
            "source_contract":"https://keepa.com/api-docs/category-lookup.html"}

def fixture():
    # Deliberately invented root and intervening topology; not real provider evidence.
    root_id=999991
    def node(cid,name,parent,children):
        return dict(domainId=2,catId=cid,name=name,parent=parent,children=children,isBrowseNode=True)
    cats={str(cid):node(cid,v[1],v[2],[]) for cid,v in LEADS.items()}
    parents={str(cid):node(cid,name,root_id,[x for x,v in LEADS.items() if v[2]==cid])
             for cid,name in PARENT_NAMES.items()}
    root=node(root_id,"Home & Kitchen",0,list(PARENT_NAMES))
    parents[str(root_id)]=root
    return dict(tokensConsumed=1,categories={str(root_id):root}),dict(tokensConsumed=1,categories=cats,categoryParents=parents)

def fixture_validation():
    return validate(*(json.dumps(x).encode() for x in fixture()))

def report():
    return {"stage":"5C","status":"OFFLINE_MAPPING_READY_PROVIDER_VERIFICATION_PENDING",
            "registry":proposed_registry(),"synthetic_validation":fixture_validation(),
            "evidence_kind":"SIMULATED","provider_requests":0,"paid_calls":0,
            "production_database_writes":0,"orders_placed":0,"verified_opportunities":0,
            "live_enabled":False,"production_ready":False}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(report(),indent=2,sort_keys=True)+"\n")
    print("OFFLINE_MAPPING_READY_PROVIDER_VERIFICATION_PENDING")

if __name__=="__main__": main()
