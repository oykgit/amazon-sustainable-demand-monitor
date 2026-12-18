import os
import unittest
from unittest.mock import MagicMock
from pathlib import Path
from datetime import datetime,timedelta,timezone

from stage4d_retention import run

class RetentionRunnerTests(unittest.TestCase):
    def test_disarmed_no_connection(self):
        connect=MagicMock()
        self.assertEqual(run({"DATABASE_INGESTION_URL":"unused","STAGE4_RESEARCH_ENABLED":"true"},connect=connect)["status"],"DISARMED")
        connect.assert_not_called()

    def test_no_admin_fallback(self):
        connect=MagicMock()
        self.assertEqual(run({"STAGE4_RETENTION_ENABLED":"true","DATABASE_ADMIN_URL":"no"},connect=connect)["status"],"RETENTION_CONFIGURATION_MISSING")
        connect.assert_not_called()

    def test_restricted_function_only(self):
        connect=MagicMock()
        c=connect.return_value.cursor.return_value.__enter__.return_value
        c.fetchall.return_value=[(2,0)]
        report=run({"STAGE4_RETENTION_ENABLED":"true","DATABASE_INGESTION_URL":"test"},connect=connect)
        self.assertEqual(report,{"status":"RETENTION_PASSED","expired_rows_deleted":2,"due_remaining":0,"provider_requests":0})
        connect.assert_called_once_with("test","monitor_ingestion")
        self.assertEqual(c.execute.call_args.args[0],"SELECT deleted_count,due_remaining FROM public.stage4_purge_expired()")

    def test_remaining_or_failure_blocks(self):
        connect=MagicMock()
        c=connect.return_value.cursor.return_value.__enter__.return_value
        c.fetchall.return_value=[(1,1)]
        env={"STAGE4_RETENTION_ENABLED":"true","DATABASE_INGESTION_URL":"test"}
        self.assertEqual(run(env,connect=connect)["status"],"RETENTION_REVIEW_REQUIRED")
        connect.side_effect=RuntimeError("secret password")
        r=run(env,connect=connect)
        self.assertEqual(r["status"],"RETENTION_REVIEW_REQUIRED")
        self.assertNotIn("secret",str(r))

    def test_invalid_result_never_claims_success(self):
        connect=MagicMock()
        c=connect.return_value.cursor.return_value.__enter__.return_value
        c.fetchall.return_value=[(-1,0)]
        self.assertEqual(run({"STAGE4_RETENTION_ENABLED":"true","DATABASE_INGESTION_URL":"test"},connect=connect)["status"],"RETENTION_REVIEW_REQUIRED")

@unittest.skipUnless(os.environ.get("STAGE4B_DISPOSABLE_PG")=="1","isolated PostgreSQL CI only")
class RetentionPostgresTests(unittest.TestCase):
    def test_migration_purge_and_grants(self):
        import psycopg2
        conn=psycopg2.connect(host="127.0.0.1",port=5432,dbname="stage4test",user="stage4test",password="stage4test",connect_timeout=5)
        try:
            with conn,conn.cursor() as c:
                c.execute("SELECT current_database(),current_user")
                self.assertEqual(c.fetchone(),("stage4test","stage4test"))
                # Isolated DB only. Reset prior integration fixtures, never use production URLs.
                c.execute("DROP VIEW IF EXISTS public.stage4_retention_status,public.stage4_commissioning_status")
                c.execute("DROP FUNCTION IF EXISTS public.stage4_purge_expired()")
                c.execute("DROP TABLE IF EXISTS public.stage4_retention_audit,public.stage4_candidates,public.stage4_categories,public.stage4_research_policy,public.stage4_pilot_requests,public.stage4_pilot_control")
                for role in ("monitor_ingestion","monitor_reader"):
                    c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s",(role,))
                    if not c.fetchone(): c.execute("CREATE ROLE "+role+" NOLOGIN")
            with conn,conn.cursor() as c:
                c.execute(Path("migrations/stage4c_research.sql").read_text())
                c.execute(Path("migrations/stage4d_retention.sql").read_text())
                c.execute("SELECT clock_timestamp()"); now=c.fetchone()[0]
                before=(now-timedelta(days=1)).isoformat()
                after=(now+timedelta(days=1)).isoformat()
                c.execute("INSERT INTO stage4_pilot_control VALUES (1,%s,%s,'DISARMED',0,0,0)",(before,after))
                c.execute("INSERT INTO stage4_research_policy VALUES (1,'PROVIDER_APPROVED','TEST TERMS',%s)",(after,))
                c.execute("INSERT INTO stage4_pilot_requests VALUES ('request','finder','hash',%s,%s,12,11,'COMPLETE')",(before,before[:10]))
                for asin,expiry in (("TEST000001",before),("TEST000002",after)):
                    c.execute("INSERT INTO stage4_candidates(asin,first_claim,first_seen,expires,provenance,state,assessment,source_digest) VALUES (%s,'request',%s,%s,'PROVIDER_APPROVED','ASSESSED','synthetic payload','digest')",(asin,before,expiry))
                c.execute("SELECT has_function_privilege('monitor_ingestion','public.stage4_purge_expired()','EXECUTE'),has_function_privilege('monitor_reader','public.stage4_purge_expired()','EXECUTE'),has_table_privilege('monitor_ingestion','public.stage4_candidates','DELETE'),has_table_privilege('monitor_ingestion','public.stage4_retention_audit','INSERT'),has_table_privilege('monitor_reader','public.stage4_retention_status','SELECT')")
                self.assertEqual(c.fetchone(),(True,False,False,False,True))
                c.execute("SET LOCAL ROLE monitor_ingestion")
                c.execute("SELECT * FROM public.stage4_purge_expired()"); self.assertEqual(c.fetchone(),(1,0))
                c.execute("SELECT * FROM public.stage4_purge_expired()"); self.assertEqual(c.fetchone(),(0,0))
                c.execute("RESET ROLE")
                c.execute("SELECT asin FROM stage4_candidates"); self.assertEqual(c.fetchall(),[("TEST000002",)])
                c.execute("SELECT count(*) FROM stage4_pilot_requests"); self.assertEqual(c.fetchone(),(1,))
                c.execute("UPDATE stage4_research_policy SET retention_end=%s",(before,))
                c.execute("SET LOCAL ROLE monitor_ingestion")
                c.execute("SELECT * FROM public.stage4_purge_expired()"); self.assertEqual(c.fetchone(),(1,0))
                c.execute("RESET ROLE")
                c.execute("SET LOCAL ROLE monitor_reader")
                c.execute("SELECT deleted_count,due_remaining FROM public.stage4_retention_status")
                self.assertEqual(c.fetchone(),(2,0))
        finally:
            conn.close()

class RetentionReaderTests(unittest.TestCase):
    def test_reads_only_aggregate_status(self):
        from unittest.mock import patch
        from stage4_service import read_retention_status
        with patch("stage4_service._connect") as connect:
            c=connect.return_value.cursor.return_value.__enter__.return_value
            c.fetchall.return_value=[(datetime.now(timezone.utc),3,0)]
            r=read_retention_status({"DATABASE_READER_URL":"test"})
            self.assertEqual(r["status"],"RETENTION_CHECKED")
            self.assertEqual(r["deleted_today"],3)
            connect.assert_called_once_with("test","monitor_reader")
            self.assertIn("public.stage4_retention_status",c.execute.call_args.args[0])
    def test_stale_cleanup_blocks(self):
        from unittest.mock import patch
        from stage4_service import read_retention_status
        with patch("stage4_service._connect") as connect:
            c=connect.return_value.cursor.return_value.__enter__.return_value
            c.fetchall.return_value=[(datetime.now(timezone.utc)-timedelta(hours=27),0,0)]
            self.assertEqual(read_retention_status({"DATABASE_READER_URL":"test"})["status"],"RETENTION_REVIEW_REQUIRED")
