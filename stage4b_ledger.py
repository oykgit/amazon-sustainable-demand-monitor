"""Transactional shared ledger for the fixed Stage 4 pilot.

PostgreSQL is the planned production backend; SQLite is for offline tests only.
No connection string, migration or production configuration is loaded here.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from stage4_pilot_policy import evaluate, RESERVE
from stage4b_transport import Request

UTC=timezone.utc

# Same schema contract for a disposable SQLite database or PostgreSQL.
SCHEMA = """
CREATE TABLE stage4_pilot_control (
    id INTEGER PRIMARY KEY CHECK (id=1),
    start_utc TEXT NOT NULL,
    renewal_utc TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('TEST_ONLY','DISARMED','LIVE_APPROVED')),
    cost_verified INTEGER NOT NULL CHECK (cost_verified IN (0,1)),
    retention_verified INTEGER NOT NULL CHECK (retention_verified IN (0,1)),
    balance INTEGER NOT NULL CHECK (balance>=0)
);
CREATE TABLE stage4_pilot_requests (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('finder','history')),
    fingerprint TEXT NOT NULL UNIQUE,
    created TEXT NOT NULL,
    day TEXT NOT NULL,
    reserved INTEGER NOT NULL CHECK(reserved=12),
    actual INTEGER CHECK(actual>=0),
    state TEXT NOT NULL CHECK(state IN ('CLAIMED','COMPLETE','UNCERTAIN','OVERRUN')),
    UNIQUE(day,kind)
);
"""

class PilotLedger:
    def __init__(self, connect, *, dialect, test_clock=None):
        if dialect not in ("sqlite","postgres"):
            raise ValueError("UNSUPPORTED_DATABASE")
        if dialect=="postgres" and test_clock is not None:
            raise ValueError("POSTGRES_CLOCK_REQUIRED")
        self.connect=connect
        self.dialect=dialect
        self.test_clock=test_clock

    def _sql(self, statement):
        return statement.replace("?","%s") if self.dialect=="postgres" else statement

    def _execute(self,cursor,statement,args=()):
        cursor.execute(self._sql(statement),args)
        return cursor

    @contextmanager
    def _transaction(self):
        conn=self.connect()
        c=None
        try:
            if self.dialect=="postgres":
                conn.autocommit=False
            c=conn.cursor()
            c.execute("BEGIN IMMEDIATE" if self.dialect=="sqlite" else
                      "SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            if self.dialect=="postgres":
                c.execute("SET LOCAL search_path TO public")
            yield c
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            if c is not None: c.close()
            conn.close()

    def _control(self,c):
        c.execute("SELECT start_utc,renewal_utc,mode,cost_verified,retention_verified,balance "
                  "FROM stage4_pilot_control WHERE id=1"+
                  (" FOR UPDATE" if self.dialect=="postgres" else ""))
        return c.fetchone()

    def _now(self,c):
        if self.dialect=="postgres":
            c.execute("SELECT clock_timestamp()")
            return c.fetchone()[0].astimezone(UTC)
        now=self.test_clock() if self.test_clock else datetime.now(UTC)
        if not isinstance(now,datetime) or now.utcoffset() is None:
            raise ValueError("INVALID_CLOCK")
        return now.astimezone(UTC)

    def claim(self,spec,*,live=False):
        if type(spec) is not Request:
            return {"status":"INVALID_REQUEST"}
        if live and self.dialect!="postgres":
            return {"status":"PRODUCTION_LEDGER_REQUIRED"}
        if live:
            return {"status":"INTEGRATED_PIPELINE_REQUIRED"}
        with self._transaction() as c:
            return self._claim_locked(c,spec,live=False)

    def _claim_locked(self,c,spec,*,live):
        control=self._control(c)
        if control is None:
            return {"status":"CONTROL_MISSING"}
        start,renewal,mode,cost,retention,balance=control
        if (mode!=("LIVE_APPROVED" if live else "TEST_ONLY") or
            cost!=1 or retention!=1):
            return {"status":"DISARMED"}
        now=self._now(c)
        start,renewal=datetime.fromisoformat(start),datetime.fromisoformat(renewal)
        c.execute("SELECT id,kind,created,reserved,actual,state,fingerprint "
                  "FROM stage4_pilot_requests")
        rows=c.fetchall()
        snapshot=[dict(id=r[0],kind=r[1],created=datetime.fromisoformat(r[2]),
                       reserved=r[3],actual=r[4],state=r[5]) for r in rows]
        decision=evaluate(start=start,renewal=renewal,now=now,kind=spec.kind,
                          size=spec.size,ledger=snapshot)
        if decision["status"]!="OFFLINE_PROPOSAL_WITHIN_LIMITS":
            return {"status":decision["status"]}
        # Don't begin a request near midnight or campaign expiry.
        cutoff=min(datetime.fromisoformat(decision["end_utc"]),
                   now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1))
        if cutoff-now<=timedelta(seconds=60):
            return {"status":"WINDOW_CLOSING"}
        if any(r[6]==spec.fingerprint for r in rows):
            return {"status":"DUPLICATE_BLOCKED"}
        if type(balance) is not int or balance<RESERVE:
            return {"status":"BALANCE_BLOCKED"}
        eid=uuid4().hex
        self._execute(c,"INSERT INTO stage4_pilot_requests "
                      "(id,kind,fingerprint,created,day,reserved,state) VALUES (?,?,?,?,?,?,'CLAIMED')",
                      (eid,spec.kind,spec.fingerprint,now.isoformat(),now.date().isoformat(),RESERVE))
        # Conservative debit before dispatch; unknown outcome is never refunded.
        self._execute(c,"UPDATE stage4_pilot_control SET balance=balance-? WHERE id=1",(RESERVE,))
        return {"status":"RESERVED","id":eid}

    def settle(self,eid,state,actual,balance):
        if state not in ("COMPLETE","UNCERTAIN","OVERRUN"):
            raise ValueError("INVALID_STATE")
        if actual is not None and (type(actual) is not int or not 0<=actual<=2**31-1):
            raise ValueError("INVALID_COST")
        if state=="COMPLETE" and (actual is None or actual>RESERVE or
            type(balance) is not int or not 0<=balance<=2**31-1):
            raise ValueError("INVALID_SETTLEMENT")
        if state=="OVERRUN" and (actual is None or actual<=RESERVE):
            raise ValueError("INVALID_OVERRUN")
        with self._transaction() as c:
            self._settle_locked(c,eid,state,actual,balance)

    def _settle_locked(self,c,eid,state,actual,balance):
        if self._control(c) is None:
            raise RuntimeError("CONTROL_MISSING")
        self._execute(c,"UPDATE stage4_pilot_requests SET state=?,actual=? "
                      "WHERE id=? AND state='CLAIMED'",(state,actual,eid))
        if c.rowcount!=1:
            raise RuntimeError("CLAIM_NOT_FOUND_OR_ALREADY_SETTLED")
        if state=="COMPLETE":
            self._execute(c,"UPDATE stage4_pilot_control SET balance=? WHERE id=1",(balance,))
