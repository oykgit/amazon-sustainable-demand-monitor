"""Candidate database adapter; not connected by any live entrypoint."""
import json
from datetime import datetime
from stage5d_commissioning import PostgresLedger

class Ledger(PostgresLedger):
    def __init__(self,connect):
        super().__init__(connect)
        self.day=None
        self.campaign_day=None
    def claim(self):
        value=self._call("SELECT expanded_uk.claim()")
        if value is None:return None
        self.day=datetime.fromisoformat(value["day"]).date()
        self.campaign_day=value["campaign_day"]
        return dict(campaign_day=self.campaign_day,deadline=datetime.fromisoformat(value["deadline"]))
    def authorize_send(self,step,cost):
        return self._call("SELECT expanded_uk.authorize_send(%s,%s,%s)",(self.day,step,cost)) is True
    def settle(self,step,actual,accepted):
        return self._call("SELECT expanded_uk.settle(%s,%s,%s,%s,%s)",(self.day,step,actual,accepted,"ENVELOPE_ACCEPTED" if accepted else "RESPONSE_REJECTED")) is True
    def block(self):
        return self._call("SELECT expanded_uk.block(%s)",(self.day,)) is True
    def finish(self,rows):
        return self._call("SELECT expanded_uk.finish(%s,%s::jsonb)",(self.day,json.dumps(rows,separators=(",",":")))) is True
    def finish_with_previews(self,rows,previews):
        exists=self._call("SELECT to_regprocedure('expanded_uk.finish_with_previews(date,jsonb,jsonb)') IS NOT NULL")
        if exists is False:return self.finish(rows)
        if exists is not True:raise RuntimeError("PREVIEW_SCHEMA_UNCONFIRMED")
        return self._call("SELECT expanded_uk.finish_with_previews(%s,%s::jsonb,%s::jsonb)",(self.day,json.dumps(rows,separators=(",",":")),json.dumps(previews,separators=(",",":")))) is True
    def finish_with_supplier(self,rows,previews,supplier):
        exists=self._call("SELECT to_regprocedure('expanded_uk.finish_with_supplier(date,jsonb,jsonb,jsonb)') IS NOT NULL")
        if exists is False:return self.finish_with_previews(rows,previews)
        if exists is not True:raise RuntimeError("SUPPLIER_SCHEMA_UNCONFIRMED")
        return self._call("SELECT expanded_uk.finish_with_supplier(%s,%s::jsonb,%s::jsonb,%s::jsonb)",(self.day,*[json.dumps(x,separators=(",",":")) for x in (rows,previews,supplier)])) is True
    def multi_supplier_ready(self):
        return self._call("SELECT to_regprocedure('expanded_uk.finish_with_multi_supplier(date,jsonb,jsonb,jsonb,jsonb)') IS NOT NULL") is True
    def finish_with_multi_supplier(self,rows,previews,supplier,puckator):
        return self._call("SELECT expanded_uk.finish_with_multi_supplier(%s,%s::jsonb,%s::jsonb,%s::jsonb,%s::jsonb)",(self.day,*[json.dumps(x,separators=(",",":")) for x in (rows,previews,supplier,puckator)])) is True
    def purge(self):
        return self._call("SELECT expanded_uk.purge()")
    def email_claim(self):
        # Probe before claiming. No retry of a claim after an uncertain result.
        has_supplier=self._call("SELECT to_regprocedure('expanded_uk.email_claim_with_supplier()') IS NOT NULL")
        if has_supplier is True:return self._call("SELECT expanded_uk.email_claim_with_supplier()")
        if has_supplier is not False:raise RuntimeError("EMAIL_SUPPLIER_PROBE_UNCONFIRMED")
        has_audit = self._call("SELECT to_regprocedure('expanded_uk.email_claim_with_audit()') IS NOT NULL")
        if type(has_audit) is not bool:
            raise RuntimeError("EMAIL_AUDIT_PROBE_UNCONFIRMED")
        return self._call("SELECT expanded_uk.email_claim_with_audit()" if has_audit else "SELECT expanded_uk.email_claim()")
    def email_settle(self,day,accepted):
        return self._call("SELECT expanded_uk.email_settle(%s,%s)",(day,accepted)) is True

def read_dashboard(connect):
    return PostgresLedger(connect)._call("SELECT expanded_uk.dashboard()")
