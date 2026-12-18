import concurrent.futures
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock

from stage4b_ledger import PilotLedger,SCHEMA
from stage4b_transport import Request,_run,TransportError

START=datetime(2026,12,20,tzinfo=timezone.utc)
F=Request("finder",category=123)
H=Request("history",asins=("B000000001",))

def reply(kind="finder",**kw):
    data=dict(tokensConsumed=11 if kind=="finder" else 1,tokensLeft=120)
    data.update(dict(asinList=["B000000001"],totalResults=100) if kind=="finder"
                else dict(products=[dict(asin="B000000001",domainId=2)]))
    data.update(kw)
    return json.dumps(data).encode()

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"test.sqlite"
        self.now=START
        with self.connect() as c:
            c.executescript(SCHEMA)
            c.execute("INSERT INTO stage4_pilot_control VALUES (1,?,?,'TEST_ONLY',1,1,120)",
                      (START.isoformat(),(START+timedelta(days=31)).isoformat()))
        self.ledger=PilotLedger(self.connect,dialect="sqlite",test_clock=lambda:self.now)

    def connect(self): return sqlite3.connect(self.path,timeout=10)
    def rows(self):
        with self.connect() as c: return c.execute("SELECT state,actual FROM stage4_pilot_requests").fetchall()

    def test_reservation_before_fetch_and_success(self):
        def fetch():
            self.assertEqual(self.rows(),[("CLAIMED",None)])
            return reply()
        r=_run(self.ledger,F,fetch)
        self.assertEqual(r["status"],"MOCK_COMPLETE")
        self.assertFalse(r["commercial_eligible"])
        self.assertEqual(r["provider_requests"],0)
        self.assertEqual(self.rows(),[("COMPLETE",11)])

    def test_global_uncertain_blocks_other_kind(self):
        _run(self.ledger,F,Mock(side_effect=TimeoutError()))
        fetch=Mock()
        self.assertEqual(_run(self.ledger,H,fetch)["status"],"LEDGER_REVIEW_REQUIRED")
        fetch.assert_not_called()
        self.assertEqual(self.rows(),[("UNCERTAIN",None)])

    def test_overrun_blocks_next_day_and_keeps_cost(self):
        self.assertEqual(_run(self.ledger,F,lambda:reply(tokensConsumed=15))["status"],"OVERRUN")
        self.now+=timedelta(days=1)
        self.assertEqual(self.ledger.claim(H)["status"],"LEDGER_REVIEW_REQUIRED")
        self.assertEqual(self.rows(),[("OVERRUN",15)])

    def test_crash_after_claim_survives_new_instance(self):
        self.assertEqual(self.ledger.claim(F)["status"],"RESERVED")
        restart=PilotLedger(self.connect,dialect="sqlite",test_clock=lambda:self.now)
        self.assertEqual(restart.claim(H)["status"],"LEDGER_REVIEW_REQUIRED")

    def test_parallel_claim_is_atomic(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            result=list(pool.map(lambda _:self.ledger.claim(F)["status"],range(8)))
        self.assertEqual(result.count("RESERVED"),1)
        self.assertEqual(result.count("LEDGER_REVIEW_REQUIRED"),7)
        self.assertEqual(len(self.rows()),1)

    def test_one_of_each_per_day(self):
        _run(self.ledger,F,lambda:reply())
        _run(self.ledger,H,lambda:reply("history"))
        self.assertEqual(self.ledger.claim(Request("finder",category=124))["status"],"BUDGET_BLOCKED")

    def test_campaign_duplicate_blocked_next_day(self):
        _run(self.ledger,F,lambda:reply())
        self.now+=timedelta(days=1)
        self.assertEqual(self.ledger.claim(F)["status"],"DUPLICATE_BLOCKED")

    def test_low_balance_no_claim(self):
        with self.connect() as c: c.execute("UPDATE stage4_pilot_control SET balance=11")
        self.assertEqual(self.ledger.claim(F)["status"],"BALANCE_BLOCKED")
        self.assertEqual(self.rows(),[])

    def test_unverified_or_disarmed(self):
        for field in ("cost_verified","retention_verified"):
            with self.connect() as c: c.execute(f"UPDATE stage4_pilot_control SET {field}=0")
            self.assertEqual(self.ledger.claim(F)["status"],"DISARMED")
            with self.connect() as c: c.execute(f"UPDATE stage4_pilot_control SET {field}=1")
        with self.connect() as c: c.execute("UPDATE stage4_pilot_control SET mode='DISARMED'")
        self.assertEqual(self.ledger.claim(F)["status"],"DISARMED")

    def test_expiry_and_midnight_margin(self):
        self.now=START+timedelta(days=30)
        self.assertEqual(self.ledger.claim(F)["status"],"OUTSIDE_WINDOW")
        self.now=START+timedelta(hours=23,minutes=59,seconds=30)
        self.assertEqual(self.ledger.claim(F)["status"],"WINDOW_CLOSING")

    def test_fixed_campaign_limit(self):
        for i in range(30):
            self.now=START+timedelta(days=i)
            f=Request("finder",category=i+1)
            h=Request("history",asins=(f"B{i:09}",))
            self.assertEqual(_run(self.ledger,f,lambda:reply())["status"],"MOCK_COMPLETE")
            self.assertEqual(_run(self.ledger,h,lambda:reply("history",products=[]))["status"],"MOCK_COMPLETE")
        self.assertEqual(len(self.rows()),60)
        with self.connect() as c:
            total=c.execute("SELECT SUM(reserved) FROM stage4_pilot_requests").fetchone()[0]
        self.assertEqual(total,720)

    def test_settlement_once_only(self):
        eid=self.ledger.claim(F)["id"]
        self.ledger.settle(eid,"COMPLETE",11,100)
        with self.assertRaises(RuntimeError): self.ledger.settle(eid,"COMPLETE",11,100)

    def test_live_sqlite_never_claims(self):
        self.assertEqual(self.ledger.claim(F,live=True)["status"],"PRODUCTION_LEDGER_REQUIRED")

    def test_provider_error_records_known_cost(self):
        self.assertEqual(_run(self.ledger,F,lambda:reply(error={"msg":"hidden"}))["status"],"UNCERTAIN")
        self.assertEqual(self.rows(),[("UNCERTAIN",11)])

    def test_invalid_cost_settlement_keeps_claim(self):
        eid=self.ledger.claim(F)["id"]
        with self.assertRaises(ValueError): self.ledger.settle(eid,"COMPLETE",13,30)
        self.assertEqual(self.rows(),[("CLAIMED",None)])
