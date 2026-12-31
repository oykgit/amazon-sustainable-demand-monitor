"""Private aggregate report formatter and no-retry email prototype."""
from datetime import date
import broad_discovery_plan as plan
from expanded_campaign import integer
from expanded_screening_audit import LABELS,validate_daily

INDEX = {f.key:f.group for day in plan.DAYS for f in day}
FIELDS = {"day","state","requests","known_tokens","unresolved","screened",
          "preliminary","seven_day_runs","seven_day_tokens","seven_day_unresolved","family_coverage"}
def email_report(payload):
    if type(payload) is not dict or set(payload) not in (FIELDS,FIELDS|{'rejection_counts'},FIELDS|{'supplier_counts'},FIELDS|{'rejection_counts','supplier_counts'}):
        raise ValueError("PAYLOAD")
    day=date.fromisoformat(payload["day"]).isoformat()
    if day!=payload["day"] or payload["state"] not in ("COMPLETE","CLAIMED","BLOCKED","NO_RUN"):
        raise ValueError("PAYLOAD")
    for k in FIELDS-{"day","state","family_coverage"}:
        if not integer(payload[k],0,133*2147483647):
            raise ValueError("PAYLOAD")
    if (payload["requests"]>19 or payload["screened"]>70 or payload["preliminary"]>payload["screened"]
            or payload["seven_day_runs"]>7 or payload["unresolved"]>payload["requests"]
            or payload["seven_day_unresolved"]>133):
        raise ValueError("PAYLOAD")
    coverage=payload["family_coverage"]
    if type(coverage) is not list or len(coverage)>7:
        raise ValueError("COVERAGE")
    seen=set();rows=[]
    for r in coverage:
        if (type(r) is not dict or set(r)!={"family","category_group","search_accepted","visible_screens","preliminary"}
                or type(r["family"]) is not str or r["family"] not in INDEX or r["family"] in seen
                or r["category_group"]!=INDEX[r["family"]] or type(r["search_accepted"]) is not bool
                or not integer(r["visible_screens"],0,10) or not integer(r["preliminary"],0,r["visible_screens"])
                or (not r["search_accepted"] and r["visible_screens"])):
            raise ValueError("COVERAGE")
        seen.add(r["family"])
        rows.append((r["family"],r["search_accepted"],r["visible_screens"],r["preliminary"]))
    if seen and not any(seen=={f.key for f in day_families} for day_families in plan.DAYS):
        raise ValueError("COVERAGE")
    if (payload["state"]=="COMPLETE" and (len(rows)!=7 or not all(r[1] for r in rows))
            or sum(r[2] for r in rows)!=payload["screened"] or sum(r[3] for r in rows)!=payload["preliminary"]):
        raise ValueError("COVERAGE")
    audit = None
    if 'rejection_counts' in payload:
        audit = validate_daily(payload['rejection_counts'],payload['screened'],payload['preliminary'])
    label="expanded UK research status"
    if payload["unresolved"] or payload["state"]!="COMPLETE" or payload["known_tokens"]>140 or payload["seven_day_tokens"]>980:
        label="expanded UK research attention required"
    elif payload["preliminary"]:
        label="expanded UK preliminary demand review"
    lines=[f"Private operational summary for {day} UTC",
           f"Research state: {payload['state']}",
           f"Requests: {payload['requests']}; known tokens: {payload['known_tokens']}; unresolved/rejected: {payload['unresolved']}",
           f"Accepted family searches: {sum(r[1] for r in rows)}/{len(rows)}",
           f"Currently visible product screens: {payload['screened']}; preliminary demand screens: {payload['preliminary']}",
           "Family coverage (accepted search / visible screens / preliminary):"]
    lines.extend(f"{f.replace('_',' ')}: {'yes' if a else 'no'} / {s} / {p}" for f,a,s,p in sorted(rows))
    if audit:
        lines.append("Screening outcomes (visible evidence only):")
        lines.extend(f"{LABELS[k]}: {n}" for k,n in sorted(audit.items(),key=lambda p:(-p[1],p[0])))
    else:
        lines.append("Screening outcome breakdown unavailable or no currently visible evidence.")
    if "supplier_counts" in payload:
        counts=payload["supplier_counts"]
        names={"NO_EXACT_CATALOGUE_MATCH":"No exact supplier match","CATALOGUE_MATCH_HELD":"Supplier identity or stock hold","SUPPLIER_FEED_UNAVAILABLE":"Supplier feed unavailable","PRODUCT_IDENTIFIER_OR_PACK_HOLD":"Missing exact identifier or single-pack evidence","EXACT_GTIN_CATALOGUE_LEAD":"Exact catalogue leads; no verified cost","INDICATIVE_RESELLING_SCENARIO":"Indicative reselling cost scenarios"}
        if type(counts) is not dict or any(k not in names or not integer(v,1,70) for k,v in counts.items()) or sum(counts.values())>payload["preliminary"]:raise ValueError("SUPPLIER_COUNTS")
        lines.append("Supplier screening (visible evidence only):")
        lines.extend(f"{names[k]}: {v}" for k,v in sorted(counts.items()))
        if not counts:lines.append("No current supplier assessments.")
    lines += [f"Seven-day accounting: {payload['seven_day_runs']} runs; {payload['seven_day_tokens']} known tokens; {payload['seven_day_unresolved']} unresolved/rejected.",
              "Commercial verification: NOT ENABLED. No confirmed-opportunity count is available. Catalogue and fee scenarios are indicative; actual sourcing quotes, seller eligibility, tax, safety and IP remain unverified.",
              "Evidence expires; zero visible rows does not necessarily mean zero products were screened. No purchasing instruction. Do not retry an uncertain request or message."]
    return f"Amazon Monitor {label} — {day}", "\n".join(lines)

def send_daily(ledger,sender,env):
    try:
        payload=ledger.email_claim()
    except Exception:
        return "EMAIL_CLAIM_UNCONFIRMED_NO_RETRY"
    if payload is None:return "EMAIL_NOT_CLAIMED"
    try:
        subject,body=email_report(payload)
        r=sender(subject,body,env)
        accepted=type(r) is dict and r.get("accepted") is True and isinstance(r.get("message_id"),str) and bool(r["message_id"].strip())
    except Exception:
        accepted=False
    try:
        if ledger.email_settle(payload["day"],accepted) is not True:
            return "EMAIL_SETTLEMENT_UNCONFIRMED_NO_RETRY"
    except Exception:
        return "EMAIL_SETTLEMENT_UNCONFIRMED_NO_RETRY"
    return "EMAIL_ACCEPTED" if accepted else "EMAIL_UNCONFIRMED_NO_RETRY"
