import unittest
from datetime import datetime, timedelta, timezone
from stage4_pilot_policy import evaluate

START = datetime(2026, 12, 20, tzinfo=timezone.utc)

def check(**kwargs):
    args = dict(start=START, renewal=START+timedelta(days=31),
                now=START, kind="finder", size=50, ledger=[])
    args.update(kwargs)
    return evaluate(**args)

def row(i=0, kind="finder", **kwargs):
    data = dict(id=f"{i}-{kind}", kind=kind, created=START+timedelta(days=i),
                reserved=12, actual=10, state="COMPLETE")
    data.update(kwargs)
    return data

class TestStage4(unittest.TestCase):
    def test_is_never_authorization(self):
        r = check()
        self.assertEqual(r["status"], "OFFLINE_PROPOSAL_WITHIN_LIMITS")
        self.assertFalse(r["live_enabled"])
        self.assertFalse(r["purchases_enabled"])
        self.assertEqual(r["paid_calls_authorized"], 0)
        self.assertEqual(r["provider_requests"], 0)
        self.assertEqual(r["production_database_writes"], 0)

    def test_window(self):
        for day in (-1, 30, 31):
            self.assertEqual(check(now=START+timedelta(days=day))["status"], "OUTSIDE_WINDOW")

    def test_renewal_buffer(self):
        self.assertEqual(check(renewal=START+timedelta(days=5),
                         now=START+timedelta(days=4))["status"], "OUTSIDE_WINDOW")

    def test_invalid_window(self):
        self.assertEqual(check(renewal=START)["status"], "INVALID_WINDOW")

    def test_naive_date(self):
        self.assertEqual(check(start=START.replace(tzinfo=None))["status"], "INVALID_INPUT")

    def test_non_midnight_start(self):
        self.assertEqual(check(start=START+timedelta(hours=1))["status"], "START_MUST_BE_UTC_MIDNIGHT")

    def test_request_sizes(self):
        for kind, size in (("finder", 51), ("history", 11), ("other", 1), ("finder", True), ("finder", 0)):
            self.assertEqual(check(kind=kind, size=size)["status"], "INVALID_REQUEST")

    def test_same_kind_blocked(self):
        self.assertEqual(check(ledger=[row()])["status"], "BUDGET_BLOCKED")

    def test_other_kind_allowed(self):
        r=check(kind="history", size=10, ledger=[row()])
        self.assertEqual(r["status"], "OFFLINE_PROPOSAL_WITHIN_LIMITS")
        self.assertEqual(r["campaign_reserved_after"], 24)

    def test_two_daily_calls_blocked(self):
        self.assertEqual(check(ledger=[row(),row(kind="history")])["status"], "BUDGET_BLOCKED")

    def test_uncertain_or_overrun_blocks(self):
        for state in ("CLAIMED", "UNCERTAIN", "OVERRUN", "UNKNOWN"):
            self.assertEqual(check(ledger=[row(state=state)])["status"], "LEDGER_REVIEW_REQUIRED")

    def test_invalid_actual(self):
        for actual in (None, -1, 13, True):
            self.assertEqual(check(ledger=[row(actual=actual)])["status"], "LEDGER_REVIEW_REQUIRED")

    def test_duplicate_and_invalid_reservation(self):
        for ledger in ([row(), row()], [row(reserved=1)], [row(1)]):
            self.assertEqual(check(ledger=ledger)["status"], "LEDGER_REVIEW_REQUIRED")

    def test_budget_boundary(self):
        ledger = [row(i, kind) for i in range(29) for kind in ("finder","history")]
        ledger.append(row(29))
        r=check(now=START+timedelta(days=29), kind="history", size=10, ledger=ledger)
        self.assertEqual(r["campaign_reserved_after"], 720)
        ledger.append(row(29, "history"))
        self.assertEqual(check(now=START+timedelta(days=29),ledger=ledger)["status"], "BUDGET_BLOCKED")

    def test_malformed_snapshot_fails_closed(self):
        for ledger in (None, [None], [{}]):
            self.assertNotEqual(check(ledger=ledger)["status"], "OFFLINE_PROPOSAL_WITHIN_LIMITS")
