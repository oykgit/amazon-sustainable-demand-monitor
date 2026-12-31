"""Bounded expanded-campaign runner, currently OFFLINE ONLY.

A ledger must commit the permit before a transport sends. The live adapter is
intentionally absent until database, provider contract and terms are verified.
"""
from datetime import datetime, timezone
import broad_discovery_plan as plan
import expanded_discovery_screen as screening
from expanded_indicative_analysis import assess
from expanded_supplier_matching import identity,assess_batch
from expanded_puckator_matching import assess_batch as assess_puckator

SUCCESS = "EXPANDED_PRIVATE_SCREEN_COMPLETE"
BLOCKED = "EXPANDED_BLOCKED_OR_UNCERTAIN_NO_RETRY"
LIVE_RELEASED = True

def integer(value, lo=0, hi=2147483647):
    return type(value) is int and lo <= value <= hi

def valid_search(data):
    a = data.get("asinList")
    return (type(a) is list and len(a) <= plan.SEARCH_LIMIT
            and all(type(x) is str and plan.ASIN.fullmatch(x) for x in a)
            and len(set(a)) == len(a))

def valid_details(data, ids):
    p = data.get("products")
    if type(p) is not list or len(p) > len(ids):
        return False
    seen = set()
    for x in p:
        if (type(x) is not dict or type(x.get("asin")) is not str
                or x["asin"] not in ids or x["asin"] in seen
                or type(x.get("domainId")) is not int or x["domainId"] != 2):
            return False
        seen.add(x["asin"])
    return True

def execute(ledger, fetch, now=None, supplier_fetch=None, puckator_fetch=None):
    """Execute a bounded ledger-backed campaign using an injected transport."""
    try:
        claim = ledger.claim()
    except Exception:
        return "CLAIM_UNCONFIRMED_NO_RETRY"
    if claim is None:
        return "CLAIM_BLOCKED"
    step = spent = 0
    balance = None
    def abort():
        try:
            ledger.block()
        except Exception:
            pass
        return BLOCKED
    def call(request, validate):
        nonlocal step, spent, balance
        cost = request["planned_tokens"]
        if (step >= plan.MAX_DAILY_REQUESTS or spent + cost > plan.MAX_DAILY_TOKENS
                or (balance is not None and balance < cost)):
            return None
        step += 1
        gated = False
        gate_called = False
        def gate():
            nonlocal gated, gate_called
            if gate_called:
                return False
            gate_called = True
            gated = ledger.authorize_send(step, cost) is True
            return gated
        try:
            data = fetch((request["endpoint"], dict(request["params"])), deadline, gate)
        except Exception:
            data = None
        if not gated:
            return None
        actual = data.get("tokensConsumed") if type(data) is dict else None
        actual = actual if integer(actual) else None
        accepted = (type(data) is dict and actual == cost
                    and integer(data.get("tokensLeft")) and not data.get("error")
                    and validate(data))
        if ledger.settle(step, actual, accepted) is not True or not accepted:
            return None
        spent += cost
        balance = data["tokensLeft"]
        return data
    try:
        day = claim["campaign_day"]
        deadline = claim["deadline"]
        if (not isinstance(deadline, datetime) or deadline.tzinfo is None
                or deadline <= datetime.now(timezone.utc)):
            return abort()
        searches = {}
        for request in plan.search_plan(day):
            data = call(request, valid_search)
            if data is None:
                return abort()
            searches[request["family"]] = data["asinList"]
        details = plan.detail_plan(day, searches)
        assigned = details["assigned_families"]
        rows = []
        previews = []
        supplier_candidates=[]
        supplier_finish=getattr(ledger,"finish_with_supplier",None) if supplier_fetch is not None else None
        enhanced = getattr(ledger, "finish_with_previews", None)
        minute = now if now is not None else int((datetime.now(timezone.utc).timestamp()-1293840000)//60)
        for request in details["batches"]:
            ids = request["params"]["asin"].split(",")
            data = call(request, lambda d: valid_details(d, set(ids)))
            if data is None:
                return abort()
            by_id = {p["asin"]: p for p in data["products"]}
            for a in ids:
                product = by_id.get(a)
                row = screening.screen(product, assigned[a], minute)
                rows.append(row)
                if enhanced:
                    previews.append(assess(product,row,minute))
                if supplier_finish:
                    supplier_candidates.append((identity(product) or "HOLD") if row["result_code"]=="PRELIMINARY_DEMAND_REVIEW" else None)
        if (len(rows) != len(assigned) or step != details["planned_requests"]
                or spent != details["planned_tokens"]):
            return abort()
        if supplier_finish:
            supplier=assess_batch(supplier_candidates,previews,deadline,fetch=supplier_fetch)
            if puckator_fetch is not None:
                puckator=assess_puckator(supplier_candidates,deadline,puckator_fetch)
                return SUCCESS if ledger.finish_with_multi_supplier(rows,previews,supplier,puckator) is True else abort()
            return SUCCESS if supplier_finish(rows,previews,supplier) is True else abort()
        return SUCCESS if (enhanced(rows,previews) if enhanced else ledger.finish(rows)) is True else abort()
    except Exception:
        return abort()

def run_live(*_args, **_kwargs):
    # Cannot be enabled through an environment variable or prior approval.
    return "EXPANDED_LIVE_NOT_RELEASED"
