import os
import unittest
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stage5e_activation import PrivateLedger, _run, mock_fetch

DSN="postgresql://postgres:postgres@127.0.0.1:5432/stage5e_test"
@unittest.skipUnless(os.environ.get("STAGE5E_LOCAL_PG")=="1","disposable PostgreSQL required")
class PrivateEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.pg=psycopg
        with psycopg.connect(DSN,autocommit=True) as conn:
            conn.execute("CREATE ROLE monitor_ingestion NOLOGIN")
            conn.execute("CREATE ROLE monitor_reader NOLOGIN")
            conn.execute(Path("sql/stage5d_commissioning.sql").read_text())
            conn.execute(Path("sql/stage5e_private_evidence.sql").read_text())
    def owner(self): return self.pg.connect(DSN)
    def restricted(self,role="monitor_ingestion"):
        conn=self.owner()
        conn.execute("SET ROLE "+role)
        conn.commit(); return conn
    def setUp(self):
        with self.owner() as c:
            c.execute("DELETE FROM stage5e.evidence")
            c.execute("UPDATE stage5e.policy SET approved=false,terms_reference=NULL,renewal_at=NULL,authorized_until=NULL,evidence_until=NULL,last_purge_at=NULL")
            c.execute("UPDATE stage5d.control SET state='DISARMED',expires_at=NULL,cost_reviewed=false,terms_reviewed=false,initial_balance_attested=NULL,reserved=0,first_actual=NULL,second_actual=NULL,claimed_at=NULL,finished_at=NULL")
        self.ledger=PrivateLedger(self.restricted)
    def arm(self):
        with self.owner() as c:
            c.execute("UPDATE stage5e.policy SET approved=true,terms_reference='DISPOSABLE TEST ONLY',renewal_at=clock_timestamp()+interval '10 days',authorized_until=clock_timestamp()+interval '2 hours',evidence_until=clock_timestamp()+interval '3 hours',last_purge_at=clock_timestamp()")
            c.execute("UPDATE stage5d.control SET state='ARMED',expires_at=clock_timestamp()+interval '1 hour',cost_reviewed=true,terms_reviewed=true,initial_balance_attested=2")
    def mock_complete(self):
        self.arm()
        # This is isolated disposable PostgreSQL. Exercise live-shaped storage
        # using fake provider bytes only; no provider transport or real credential.
        return _run(self.ledger,mock_fetch(),simulated=False)
    def test_disarmed(self): self.assertIsNone(self.ledger.claim())
    def test_stale_purge_blocks(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5e.policy SET last_purge_at=clock_timestamp()-interval '31 minutes'")
        self.assertIsNone(self.ledger.claim())
    def test_terms_blocks(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5e.policy SET terms_reference=NULL")
        self.assertIsNone(self.ledger.claim())
    def test_renewal_blocks(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5e.policy SET renewal_at=clock_timestamp()+interval '30 minutes'")
        self.assertIsNone(self.ledger.claim())
    def test_atomic_concurrent_claim(self):
        self.arm()
        with ThreadPoolExecutor(max_workers=6) as pool:
            outcomes=list(pool.map(lambda _:self.ledger.claim(),range(6)))
        self.assertEqual(sum(v is not None for v in outcomes),1)
    def test_private_evidence_and_replay(self):
        r=self.mock_complete()
        self.assertEqual(r["status"],"PRIVATE_EVIDENCE_ACCOUNTED_REVIEW_REQUIRED")
        self.assertIsNone(self.ledger.claim())
        with self.restricted("monitor_reader") as c:
            row=c.execute("SELECT payload FROM stage5e.read_private_evidence()").fetchone()
            self.assertEqual(len(row[0]["matches"]),5)
            self.assertFalse(row[0]["registry_approved"])
    def test_expired_hidden_and_deleted(self):
        self.mock_complete()
        with self.owner() as c:
            c.execute("UPDATE stage5e.evidence SET collected_at=clock_timestamp()-interval '2 hours',expires_at=clock_timestamp()-interval '1 hour'")
        with self.restricted("monitor_reader") as c:
            self.assertIsNone(c.execute("SELECT * FROM stage5e.read_private_evidence()").fetchone())
        self.assertEqual(self.ledger.purge(),1)
        with self.owner() as c: self.assertEqual(c.execute("SELECT count(*) FROM stage5e.evidence").fetchone()[0],0)
    def test_revocation_hides_and_purges(self):
        self.mock_complete()
        with self.owner() as c: c.execute("UPDATE stage5e.policy SET approved=false")
        with self.restricted("monitor_reader") as c:
            self.assertIsNone(c.execute("SELECT * FROM stage5e.read_private_evidence()").fetchone())
        self.assertEqual(self.ledger.purge(),1)
    def test_ingestion_cannot_directly_read(self):
        with self.assertRaises(self.pg.errors.InsufficientPrivilege):
            with self.restricted() as c: c.execute("SELECT * FROM stage5e.evidence")
    def test_reader_cannot_claim(self):
        with self.assertRaises(self.pg.errors.InsufficientPrivilege):
            with self.restricted("monitor_reader") as c: c.execute("SELECT stage5e.claim()")
    def test_old_path_revoked(self):
        with self.assertRaises(self.pg.errors.InsufficientPrivilege):
            with self.restricted() as c: c.execute("SELECT stage5d.claim()")
    def test_bad_evidence_does_not_settle(self):
        self.arm(); self.ledger.claim(); self.ledger.root_ok(1)
        self.assertFalse(self.ledger.finish_with_evidence(1,{"mode":"INVALID"}))
        with self.owner() as c:
            self.assertEqual(c.execute("SELECT state FROM stage5d.control").fetchone()[0],"ROOT_OK")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5e.evidence").fetchone()[0],0)
    def test_atomic_conflict_rolls_back_settlement(self):
        self.arm(); self.ledger.claim(); self.ledger.root_ok(1)
        with self.owner() as c:
            c.execute("INSERT INTO stage5e.evidence VALUES(1,clock_timestamp(),clock_timestamp()+interval '1 hour','{}'::jsonb)")
        with self.assertRaises(self.pg.errors.UniqueViolation):
            self.ledger.finish_with_evidence(1,{"mode":"PRIVATE_CATEGORY_VERIFICATION","market":"UK","registry_approved":False,"matches":[],"withheld":[]})
        with self.owner() as c: self.assertEqual(c.execute("SELECT state FROM stage5d.control").fetchone()[0],"ROOT_OK")

if __name__=="__main__": unittest.main()
