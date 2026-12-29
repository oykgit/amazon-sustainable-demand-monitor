import unittest
from datetime import datetime, timezone, timedelta
from expanded_recovery_gate import allowed

class RecoveryGate(unittest.TestCase):
    def test_allowed(self):
        for day in ("2026-12-29", "2026-12-30", "2027-01-01", "2027-01-02"):
            self.assertTrue(allowed(day, datetime.fromisoformat(day+"T18:00:00+00:00")))
    def test_reject_stale_future_wrong_year(self):
        now=datetime(2026,12,30,18,tzinfo=timezone.utc)
        for day in (None, "", "2026-12-29", "2026-12-31", "2027-12-30", "2026-12-30; echo bad"):
            self.assertFalse(allowed(day,now))
    def test_reject_outside_time_and_campaign(self):
        for value in ("2026-12-28T18:00:00+00:00","2026-12-29T16:59:00+00:00",
                      "2027-01-02T23:00:00+00:00","2027-01-03T18:00:00+00:00"):
            now=datetime.fromisoformat(value)
            self.assertFalse(allowed(now.date().isoformat(),now))
    def test_utc_and_naive(self):
        self.assertFalse(allowed("2026-12-29",datetime(2026,12,29,18)))
        self.assertTrue(allowed("2026-12-29",datetime(2026,12,29,19,tzinfo=timezone(timedelta(hours=1)))))
