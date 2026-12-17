"""Integration and preview-only safety regression."""
import ast
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from contextlib import nullcontext
import phase512_integration as m

DAY=dt.date(2026,12,17)

class FakeStreamlit:
    def __init__(self): self.calls=[]
    def __getattr__(self,name):
        def call(*args,**kw):
            self.calls.append((name,args,kw))
            if name=="columns":return [self]*args[0]
            if name=="tabs":return [nullcontext() for _ in args[0]]
        return call

class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stages=m.run_stages()
        cls.report=m.summarize(cls.stages)
    def change(self,phase,key,value):
        stages=copy.deepcopy(self.stages);stages[phase][key]=value;return stages
    def test_stage_inventory(self):self.assertEqual(len(self.report["stages"]),15)
    def test_status(self):self.assertEqual(self.report["status"],m.STATUS)
    def test_wrong_stage(self):
        with self.assertRaises(ValueError):m.summarize(self.change("5.5","status","FAILED"))
    def test_missing_stage(self):
        stages=copy.deepcopy(self.stages);del stages["5.4"]
        with self.assertRaises(ValueError):m.summarize(stages)
    def test_live_blocked(self):
        with self.assertRaises(ValueError):m.summarize(self.change("5.11","live_enabled",True))
    def test_nonzero_counter(self):
        with self.assertRaises(ValueError):m.summarize(self.change("5.8","authorized_spend_eur",1))
    def test_bool_counter(self):
        with self.assertRaises(ValueError):m.summarize(self.change("5.8","authorized_spend_eur",False))
    def test_actual_profit_blocked(self):
        with self.assertRaises(ValueError):m.summarize(self.change("5.8","actual_profit_eur",1))
    def test_nested_purchase_blocked(self):
        s=copy.deepcopy(self.stages);s["5.8"]["cases"][0]["purchase_authorized"]=True
        with self.assertRaises(ValueError):m.summarize(s)
    def test_market_blocked(self):
        with self.assertRaises(ValueError):m.summarize(self.change("5.5","marketplace","IE"))
    def test_evidence_kind(self):
        with self.assertRaises(ValueError):m.summarize(self.change("5.5","evidence_kind","LIVE"))
    def test_binding(self):
        with self.assertRaises(ValueError):m.summarize(self.change("5.11","phase510_report_sha256","0"*64))
    def test_launch_binding(self):
        s=copy.deepcopy(self.stages);s["5.10"]["upstream_digests"]["phase58_sha256"]="0"*64
        with self.assertRaises(ValueError):m.summarize(s)
    def test_legacy_identity(self):
        s=copy.deepcopy(self.stages);s["5.0E"]["products"][0]["title"]="Different"
        with self.assertRaises(ValueError):m.summarize(s)
    def test_namespace(self):
        self.assertEqual(self.report["resale"][0]["fixture_key"],"RESALE:TEST000001")
        self.assertEqual(self.report["resale"][0]["product"],"Cable clips")
        self.assertEqual(self.report["development"]["fixture_key"],"DEVELOPMENT:SILICONE_SPATULA")
        self.assertTrue(all(x["fixture_key"].startswith("CORE:") for x in self.report["core_commercial_scenarios"]))
    def test_no_actual_profit(self):self.assertIsNone(self.report["actual_profit_eur"])
    def test_no_actual_opportunity(self):self.assertEqual(self.report["actual_verified_opportunities"],0)
    def test_freshness(self):
        self.assertEqual(self.report["real_evidence_freshness"],"NOT_ESTABLISHED")
        self.assertEqual(self.report["development"]["feedback_simulation_as_of"],"2027-04-01T00:00:00Z")
    def test_no_raw_reviews(self):
        data=json.dumps(self.report)
        self.assertNotIn("Fixture 1 excerpt",data);self.assertNotIn("synthetic excerpt",data)
    def test_provisional_economics(self):
        self.assertEqual(len(self.report["development"]["cases"]),8)
        self.assertTrue(all(x["commercial_eligible"] is False for x in self.report["development"]["cases"]))
    def test_supplier_none(self):self.assertIsNone(self.report["development"]["actual_supplier_selection"])
    def test_launch_blocked(self):self.assertEqual(self.report["development"]["launch_status"],"BLOCKED_NOT_AUTHORIZED")
    def test_channel_strata(self):self.assertEqual([x["channel"] for x in self.report["development"]["feedback_comparisons"]],["FBA","FBM"])
    def test_fixture_alerts(self):self.assertTrue(any(x["topic"]=="PACKAGING" for x in self.report["development"]["feedback_alerts"]))
    def test_no_network(self):
        with patch("socket.socket.connect",side_effect=AssertionError("network forbidden")), patch("socket.create_connection",side_effect=AssertionError("network forbidden")):
            self.assertEqual(m.build()["provider_requests"],0)
    def test_deterministic_snapshot(self):self.assertEqual(m.digest(m.build()),m.digest(self.report))
    def test_unique_notices(self):
        ns=m.preview_notifications(self.report,DAY);self.assertEqual(len(ns),len(set(x["notification_id"] for x in ns)))
        self.assertTrue(all(x["delivery_status"]=="PREVIEW_ONLY" for x in ns))
    def test_notice_week_stable(self):
        a,b=[m.preview_notifications(self.report,date) for date in (DAY,DAY+dt.timedelta(days=1))]
        self.assertNotEqual(a[0]["notification_id"],b[0]["notification_id"])
        self.assertEqual(a[1],b[1])
    def test_notice_week_rollover(self):
        self.assertNotEqual(m.preview_notifications(self.report,DAY)[1]["notification_id"],
                            m.preview_notifications(self.report,DAY+dt.timedelta(days=7))[1]["notification_id"])
    def test_invalid_date(self):
        with self.assertRaises(ValueError):m.preview_notifications(self.report,"2026-12-17")
    def test_no_live_preview(self):
        r=copy.deepcopy(self.report);r["live_enabled"]=True
        with self.assertRaises(ValueError):m.preview_notifications(r,DAY)
    def test_preview_no_real_recipient(self):
        n=m.preview_notifications(self.report,DAY)[0];r=m.brevo_preview(n)
        self.assertEqual(r["to"],[{"email":"recipient@example.invalid"}])
    def test_rehearsal(self):
        r=m.rehearsal(m.preview_notifications(self.report,DAY))
        self.assertEqual(r["previews"],r["duplicate_previews_suppressed"])
        self.assertEqual(r["automatic_retries"],0);self.assertEqual(r["emails_sent"],0)
    def test_bundle_replay(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(m.publish(d,self.report,DAY),"PUBLISHED")
            target=Path(d)/DAY.isoformat(); manifest=json.loads((target/"manifest.json").read_text())
            self.assertEqual(manifest["snapshot_sha256"],m.digest(self.report))
            self.assertEqual(len(manifest["files"]),4)
            for name,digest in manifest["files"].items():self.assertEqual(hashlib.sha256((target/name).read_bytes()).hexdigest(),digest)
            self.assertEqual(m.publish(d,self.report,DAY),"ALREADY_PUBLISHED")
    def test_bundle_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            m.publish(d,self.report,DAY);r=copy.deepcopy(self.report);r["remaining_gates"].append("changed")
            with self.assertRaises(ValueError):m.publish(d,r,DAY)
    def test_bundle_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            m.publish(d,self.report,DAY);p=Path(d)/DAY.isoformat()/"phase512-report.json";p.write_text("{}")
            with self.assertRaises(ValueError):m.publish(d,self.report,DAY)
    def test_interrupted_publish(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(m.os,"rename",side_effect=OSError("interruption")):
                with self.assertRaises(OSError):m.publish(d,self.report,DAY)
            self.assertEqual(list(Path(d).iterdir()),[])
            self.assertEqual(m.publish(d,self.report,DAY),"PUBLISHED")
    def test_missing_bundle_file(self):
        with tempfile.TemporaryDirectory() as d:
            m.publish(d,self.report,DAY);(Path(d)/DAY.isoformat()/"manifest.json").unlink()
            with self.assertRaises(ValueError):m.publish(d,self.report,DAY)
    def test_html_escapes(self):
        r=copy.deepcopy(self.report);r["resale"][0]["product"]="<script>alert(1)</script>"
        html=m.render_html(r);self.assertNotIn("<script>",html);self.assertIn("&lt;script&gt;",html)
    def test_dashboard_render(self):
        st=FakeStreamlit()
        with patch.object(m,"build",return_value=self.report):m.render_workspace(st)
        self.assertEqual(sum(name=="tabs" for name,*_ in st.calls),1)
        self.assertTrue(any(name=="download_button" for name,*_ in st.calls))
    def test_dashboard_failclosed(self):
        st=FakeStreamlit()
        with patch.object(m,"build",side_effect=ValueError("private error")):m.render_workspace(st)
        self.assertTrue(any(name=="error" for name,*_ in st.calls))
        self.assertFalse(any(name=="dataframe" for name,*_ in st.calls))
        self.assertNotIn("private error",str(st.calls))
    def test_app_route_after_auth(self):
        source=(m.ROOT/"app.py").read_text();ast.parse(source)
        self.assertLess(source.index("if not require_login(st):"),source.index("Integrated intelligence (Phase 5.12)"))
        self.assertIn("from phase512_integration import render_workspace as render_integrated_workspace",source)
        self.assertIn("len(ALL_WORKSPACES) == 24",source)

if __name__=="__main__":unittest.main()
