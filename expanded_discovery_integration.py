"""Offline rehearsal of the expanded UK discovery protocol.

Consumes synthetic response envelopes only. No transport, database, scheduler,
email or credentials. No product eligibility or live authorization is inferred.
"""
from collections import Counter
import broad_discovery_plan as plan


class RehearsalBlocked(ValueError):
    """Stop at the first uncertain/rejected fixture; never retry."""


def _integer(value):
    return type(value) is int and 0 <= value <= 2147483647


def _envelope(data, expected):
    if (type(data) is not dict or data.get("error")
            or not _integer(data.get("tokensConsumed"))
            or data["tokensConsumed"] != expected
            or not _integer(data.get("tokensLeft"))):
        raise RehearsalBlocked("UNCONFIRMED_OR_REJECTED_NO_RETRY")


def rehearse_day(day, search_responses, detail_responses):
    """Return family-level aggregate accounting from synthetic fixtures.

    Each search response is keyed by its family. Details must match the exact
    planner-produced batch sequence. A missing product is held, not retried.
    Input ASINs, raw products and any derived prices are never returned.
    """
    families = plan.families(day)
    keys = {f.key for f in families}
    if type(search_responses) is not dict or set(search_responses) != keys:
        raise RehearsalBlocked("SEARCH_COVERAGE_MISMATCH")
    lists = {}
    counts = {}
    balance = None
    for f in families:
        data = search_responses[f.key]
        if balance is not None and balance < plan.SEARCH_COST:
            raise RehearsalBlocked("INSUFFICIENT_RECORDED_BALANCE")
        _envelope(data, plan.SEARCH_COST)
        balance = data["tokensLeft"]
        lists[f.key] = data.get("asinList")
    try:
        detail = plan.detail_plan(day, lists)
    except ValueError as exc:
        raise RehearsalBlocked("INVALID_SEARCH_ENVELOPE") from exc
    selected = detail["assigned_families"]
    batches = detail["batches"]
    if type(detail_responses) is not list or len(detail_responses) != len(batches):
        raise RehearsalBlocked("DETAIL_BATCH_COUNT_MISMATCH")
    returned = set()
    for b, data in zip(batches, detail_responses, strict=True):
        cost = b["planned_tokens"]
        if balance < cost:
            raise RehearsalBlocked("INSUFFICIENT_RECORDED_BALANCE")
        _envelope(data, cost)
        balance = data["tokensLeft"]
        expected = set(b["params"]["asin"].split(","))
        products = data.get("products")
        if type(products) is not list or len(products) > len(expected):
            raise RehearsalBlocked("INVALID_DETAIL_ENVELOPE")
        seen = set()
        for p in products:
            if (type(p) is not dict or type(p.get("asin")) is not str
                    or p["asin"] not in expected or p["asin"] in seen
                    or type(p.get("domainId")) is not int or p["domainId"] != 2):
                raise RehearsalBlocked("INVALID_DETAIL_IDENTITY")
            seen.add(p["asin"])
        returned.update(seen)
    assigned_counts = Counter(selected.values())
    returned_counts = Counter(selected[a] for a in returned)
    for f in families:
        n = assigned_counts[f.key]
        r = returned_counts[f.key]
        counts[f.key] = {
            "group": f.group, "search_returned": len(lists[f.key]),
            "selected": n, "details_received": r, "missing_details": n-r,
            # Existing production risk policy remains unchanged; every fixture
            # is held until broader family-specific eligibility is reviewed.
            "eligibility_review_required": r,
            "preliminary_demand": 0, "confirmed_opportunities": 0,
        }
    return {
        "mode": "OFFLINE_SYNTHETIC_REHEARSAL", "day": day,
        "requests": detail["planned_requests"], "tokens": detail["planned_tokens"],
        "families": counts, "provider_calls": 0, "live_authorized": False,
        "commercial_eligible": False,
    }


def rehearse_campaign(fixtures):
    """Exactly seven days; no additional day, replacement run or retry."""
    if type(fixtures) is not dict or set(fixtures) != set(range(1, 8)) or any(type(d) is not int for d in fixtures):
        raise RehearsalBlocked("CAMPAIGN_DAY_MISMATCH")
    runs = [rehearse_day(d, *fixtures[d]) for d in range(1, 8)]
    requests = sum(r["requests"] for r in runs)
    tokens = sum(r["tokens"] for r in runs)
    if requests > plan.MAX_CAMPAIGN_REQUESTS or tokens > plan.MAX_CAMPAIGN_TOKENS:
        raise RehearsalBlocked("CAMPAIGN_BUDGET_EXCEEDED")
    return {"runs": runs, "requests": requests, "tokens": tokens,
            "provider_calls": 0, "live_authorized": False,
            "commercial_eligible": False}
