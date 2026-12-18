"""Offline-only Stage 4 proposal evaluator; never reserves or dispatches requests."""
from collections import Counter
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
DAYS = 30
MAX_CALLS = 60
MAX_TOKENS = 720
DAILY_CALLS = 2
DAILY_TOKENS = 24
RESERVE = 12
KINDS = {"finder": 50, "history": 10}


def _utc(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("OFFSET_REQUIRED")
    return value.astimezone(UTC)


def evaluate(*, start, renewal, now, kind, size, ledger):
    """Assess a proposed request against a complete, campaign-scoped snapshot.

    A successful result is only arithmetic eligibility for offline planning.
    Live integration must perform the same checks and claim atomically in its
    durable ledger; caller-provided snapshots cannot authorize expenditure.
    """
    base = dict(mode="PREPARATION_ONLY", live_enabled=False,
                provider_requests=0, paid_calls_authorized=0,
                production_database_writes=0, purchases_enabled=False)
    def result(status, **extra):
        return dict(base, status=status, **extra)
    try:
        start, renewal, now = map(_utc, (start, renewal, now))
        if start != start.replace(hour=0, minute=0, second=0, microsecond=0):
            return result("START_MUST_BE_UTC_MIDNIGHT")
        end = min(start + timedelta(days=DAYS), renewal - timedelta(days=1))
        if end <= start:
            return result("INVALID_WINDOW")
        if not start <= now < end:
            return result("OUTSIDE_WINDOW")
        if kind not in KINDS or type(size) is not int or not 1 <= size <= KINDS[kind]:
            return result("INVALID_REQUEST")
        if not isinstance(ledger, (tuple, list)):
            return result("INVALID_LEDGER")
        seen, per_day, per_kind, tokens = set(), Counter(), Counter(), Counter()
        for row in ledger:
            if not isinstance(row, dict):
                return result("INVALID_LEDGER")
            eid, k = row["id"], row["kind"]
            stamp, reserved, actual = _utc(row["created"]), row["reserved"], row["actual"]
            if (not isinstance(eid, str) or not eid or eid in seen or k not in KINDS
                or not start <= stamp <= now or stamp >= end
                or type(reserved) is not int or reserved != RESERVE
                or row["state"] != "COMPLETE"
                or type(actual) is not int or not 0 <= actual <= reserved):
                return result("LEDGER_REVIEW_REQUIRED")
            seen.add(eid)
            day = stamp.date()
            per_day[day] += 1
            per_kind[day, k] += 1
            tokens[day] += max(reserved, actual)
            if per_day[day] > DAILY_CALLS or per_kind[day, k] > 1 or tokens[day] > DAILY_TOKENS:
                return result("LEDGER_REVIEW_REQUIRED")
        total = sum(tokens.values())
        if len(seen) > MAX_CALLS or total > MAX_TOKENS:
            return result("LEDGER_REVIEW_REQUIRED")
        day = now.date()
        if (len(seen) + 1 > MAX_CALLS or total + RESERVE > MAX_TOKENS
            or per_day[day] + 1 > DAILY_CALLS
            or tokens[day] + RESERVE > DAILY_TOKENS or per_kind[day, kind]):
            return result("BUDGET_BLOCKED")
        return result("OFFLINE_PROPOSAL_WITHIN_LIMITS",
                      proposed_reservation=RESERVE,
                      campaign_reserved_after=total + RESERVE,
                      end_utc=end.isoformat())
    except (ValueError, TypeError, KeyError, OverflowError):
        return result("INVALID_INPUT")
