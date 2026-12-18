import unittest
from unittest.mock import patch,MagicMock

from stage4_service import read_status,scheduled,notification_rehearsal

class ServiceTests(unittest.TestCase):
    def test_schedule_disarmed_even_with_config(self):
        with patch("stage4_service._connect") as conn, patch("stage4_service.pipeline.run_live_day") as run:
            r=scheduled({"STAGE4_RESEARCH_ENABLED":"true","DATABASE_INGESTION_URL":"fake","KEEPA_API_KEY":"fake"})
            self.assertEqual(r["status"],"DISARMED")
            self.assertEqual(r["provider_requests"],0)
            conn.assert_not_called();run.assert_not_called()

    def test_reader_never_falls_back_to_admin(self):
        with patch("stage4_service._connect") as conn:
            self.assertEqual(read_status({"DATABASE_ADMIN_URL":"fake","DATABASE_URL":"fake"})["status"],"READER_NOT_CONFIGURED")
            conn.assert_not_called()

    def test_reader_error_is_safe(self):
        with patch("stage4_service._connect",side_effect=RuntimeError("secret_value")):
            r=read_status({"DATABASE_READER_URL":"fake"})
            self.assertEqual(r["status"],"STATUS_UNAVAILABLE")
            self.assertNotIn("secret_value",str(r))

    def test_reader_queries_only_aggregate(self):
        with patch("stage4_service._connect") as factory:
            connection=factory.return_value
            cursor=connection.cursor.return_value.__enter__.return_value
            cursor.fetchall.return_value=[("DISARMED",0,0,0,0)]
            r=read_status({"DATABASE_READER_URL":"fake"})
            self.assertEqual(r["status"],"STATUS_AVAILABLE")
            self.assertEqual(r["request_count"],0)
            factory.assert_called_once_with("fake","monitor_reader")
            statements=[x.args[0] for x in cursor.execute.call_args_list]
            self.assertIn("SET TRANSACTION READ ONLY",statements)
            self.assertIn("FROM public.stage4_commissioning_status",statements[-1])
            self.assertFalse(any("stage4_candidates" in x for x in statements))

    def test_mock_notifications_dedup_and_uncertain(self):
        r=notification_rehearsal({"mode":"SIMULATED","commercial_eligible":False,"candidates":[],
                                  "ledger":{},"day":"2026-12-20","week":"2026-W51"})
        self.assertEqual(r["actual_emails"],0)
        self.assertEqual(r["replay"],["DUPLICATE"]*2)
        self.assertEqual(r["retry"],"NOT_CLAIMED")

    def test_reject_live_notification_payload(self):
        with self.assertRaises(ValueError):
            notification_rehearsal({"mode":"PROVIDER_UNVERIFIED","commercial_eligible":False})
