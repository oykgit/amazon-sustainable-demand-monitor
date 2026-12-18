"""Integrated pilot runner. Default and released state is offline rehearsal only."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

from phase51c_assessment import screen
from stage4b_ledger import PilotLedger
from stage4b_transport import Request, TransportError, parse, _exchange

UTC=timezone.utc
LIVE_RELEASED=False

RESEARCH_SCHEMA="""
CREATE TABLE stage4_research_policy (
 id INTEGER PRIMARY KEY CHECK(id=1),
 provenance TEXT NOT NULL CHECK(provenance IN ('FIXTURE_ONLY','PROVIDER_APPROVED')),
 terms_reference TEXT NOT NULL,
 retention_end TEXT NOT NULL
);
CREATE TABLE stage4_categories (
 category BIGINT PRIMARY KEY CHECK(category>0)
);
CREATE TABLE stage4_candidates (
 asin TEXT PRIMARY KEY,
 first_claim TEXT NOT NULL REFERENCES stage4_pilot_requests(id),
 first_seen TEXT NOT NULL,
 expires TEXT NOT NULL,
 provenance TEXT NOT NULL CHECK(provenance IN ('FIXTURE_ONLY','PROVIDER_APPROVED')),
 history_claim TEXT REFERENCES stage4_pilot_requests(id),
 state TEXT NOT NULL CHECK(state IN ('PENDING','REQUESTED','MISSING','HELD','ASSESSED')),
 assessment TEXT,
 source_digest TEXT
);
"""

def _instant(value):
    dt=datetime.fromisoformat(value)
    if dt.utcoffset() is None: raise ValueError("UTC_REQUIRED")
    return dt.astimezone(UTC)

class IntegratedLedger(PilotLedger):
    def _research(self,c,live):
        control=self._control(c)
        if not control: return None
        start,renewal,mode,cost,retention,_=control
        if mode!=("LIVE_APPROVED" if live else "TEST_ONLY") or cost!=1 or retention!=1:
            return None
        c.execute("SELECT provenance,terms_reference,retention_end FROM stage4_research_policy WHERE id=1")
        policy=c.fetchone()
        if not policy or policy[0]!=("PROVIDER_APPROVED" if live else "FIXTURE_ONLY") or not policy[1].strip():
            return None
        now=self._now(c)
        if live:
            # A missing, stale or unsuccessful independent retention job blocks paid requests.
            c.execute("SELECT last_checked_at,due_remaining FROM public.stage4_retention_status")
            cleanup=c.fetchone()
            if not cleanup or cleanup[1]!=0 or not timedelta(0)<=now-cleanup[0]<=timedelta(hours=26):
                return None
        first=_instant(start)
        end=min(first+timedelta(days=30),_instant(renewal)-timedelta(days=1),_instant(policy[2]))
        return now,first,end,policy[0]

    def claim(self,*args,**kwargs):
        return {"status":"USE_AUTOMATIC_SELECTION"}

    def claim_next(self,kind,*,live=False):
        if live and (not LIVE_RELEASED or self.dialect!="postgres"):
            return {"status":"LIVE_RELEASE_BLOCKED"}
        if kind not in ("finder","history"): return {"status":"INVALID_KIND"}
        with self._transaction() as c:
            research=self._research(c,live)
            if not research: return {"status":"RESEARCH_DISARMED"}
            now,first,end,provenance=research
            if not first<=now<end or end-now<=timedelta(seconds=60):
                return {"status":"RESEARCH_WINDOW_CLOSED"}
            c.execute("SELECT COUNT(*) FROM stage4_pilot_requests WHERE state<>'COMPLETE'")
            if c.fetchone()[0]: return {"status":"LEDGER_REVIEW_REQUIRED"}
            if kind=="finder":
                c.execute("SELECT category FROM stage4_categories ORDER BY category")
                cats=[r[0] for r in c.fetchall()]
                if not cats: return {"status":"NO_APPROVED_CATEGORIES"}
                c.execute("SELECT COUNT(*) FROM stage4_pilot_requests WHERE kind='finder'")
                n=c.fetchone()[0]
                spec=Request("finder",category=cats[n%len(cats)],page=n//len(cats))
            else:
                self._execute(c,"SELECT asin FROM stage4_candidates WHERE state='PENDING' "
                              "AND provenance=? AND expires>? ORDER BY first_seen,asin LIMIT 10",
                              (provenance,now.isoformat()))
                asins=tuple(r[0] for r in c.fetchall())
                if not asins: return {"status":"NO_NEW_CANDIDATES"}
                spec=Request("history",asins=asins)
            claim=self._claim_locked(c,spec,live=live)
            if claim["status"]!="RESERVED": return claim
            if kind=="history":
                for asin in spec.asins:
                    self._execute(c,"UPDATE stage4_candidates SET state='REQUESTED',history_claim=? "
                                  "WHERE asin=? AND state='PENDING'",(claim["id"],asin))
                    if c.rowcount!=1: raise RuntimeError("HISTORY_CLAIM_CONFLICT")
            return dict(claim,spec=spec)

    def verify_dispatch(self,claim,*,live):
        with self._transaction() as c:
            research=self._research(c,live)
            if not research: return False
            now,first,end,_=research
            self._execute(c,"SELECT state,kind,fingerprint,day FROM stage4_pilot_requests WHERE id=?",(claim["id"],))
            row=c.fetchone()
            cutoff=min(end,now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1))
            if first<=now<cutoff and cutoff-now>timedelta(seconds=60) and row==("CLAIMED",claim["spec"].kind,claim["spec"].fingerprint,now.date().isoformat()):
                return cutoff
            return None

    def finish(self,claim,raw,*,live=False):
        spec=claim["spec"]
        try:
            actual,balance,rows=parse(raw,spec)
        except TransportError as exc:
            self.settle(claim["id"],"OVERRUN" if exc.code=="TOKEN_OVERRUN" else "UNCERTAIN",exc.actual,None)
            return "REVIEW_REQUIRED"
        with self._transaction() as c:
            research=self._research(c,live)
            if not research:
                self._settle_locked(c,claim["id"],"UNCERTAIN",actual,None)
                return "REVIEW_REQUIRED"
            now,first,end,provenance=research
            self._execute(c,"SELECT state,kind,fingerprint,day FROM stage4_pilot_requests WHERE id=?",(claim["id"],))
            if c.fetchone()!=("CLAIMED",spec.kind,spec.fingerprint,now.date().isoformat()) or not first<=now<end:
                self._settle_locked(c,claim["id"],"UNCERTAIN",actual,None)
                return "REVIEW_REQUIRED"
            if spec.kind=="finder":
                for asin in rows:
                    self._execute(c,"INSERT INTO stage4_candidates(asin,first_claim,first_seen,expires,provenance,state) "
                                  "VALUES (?,?,?,?,?,'PENDING') ON CONFLICT(asin) DO NOTHING",
                                  (asin,claim["id"],now.isoformat(),end.isoformat(),provenance))
            else:
                by_asin={r["asin"]:r for r in rows}
                for asin in spec.asins:
                    assessment=None
                    if asin not in by_asin: state="MISSING"
                    else:
                        try:
                            assessment=screen(by_asin[asin],now)
                            # Explicit provenance of the response, not commercial verification.
                            assessment["evidence_kind"]="PROVIDER_UNVERIFIED" if live else "SIMULATED"
                            assessment["commercial_eligible"]=False
                            assessment["classification"]="NON_INGESTIBLE_STATUS_UNVERIFIED"
                            state="ASSESSED"
                        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):
                            state="HELD"
                    self._execute(c,"UPDATE stage4_candidates SET state=?,assessment=?,source_digest=? "
                                  "WHERE asin=? AND history_claim=? AND state='REQUESTED'",
                                  (state,json.dumps(assessment,sort_keys=True,allow_nan=False) if assessment else None,
                                   hashlib.sha256(raw).hexdigest(),asin,claim["id"]))
                    if c.rowcount!=1: raise RuntimeError("HISTORY_STATE_CONFLICT")
            self._settle_locked(c,claim["id"],"COMPLETE",actual,balance)
            return "COMPLETE"

    def report(self,*,live=False):
        base=dict(mode="PROVIDER_UNVERIFIED" if live else "SIMULATED",commercial_eligible=False,
                  verified_opportunities=0,emails_sent=0,orders_placed=0,actual_profit=None)
        with self._transaction() as c:
            research=self._research(c,live)
            if not research: return dict(base,status="RESEARCH_DISARMED",candidates=[])
            now,first,end,provenance=research
            if not first<=now<end: return dict(base,status="DATA_WITHHELD",candidates=[])
            c.execute("SELECT state,COUNT(*),COALESCE(SUM(reserved),0),COALESCE(SUM(actual),0) "
                      "FROM stage4_pilot_requests GROUP BY state")
            ledger={state:dict(calls=n,reserved=res,reported_actual=act) for state,n,res,act in c.fetchall()}
            self._execute(c,"SELECT asin,state,assessment FROM stage4_candidates WHERE provenance=? AND expires>? ORDER BY asin",
                          (provenance,now.isoformat()))
            candidates=[dict(asin=a,state=s,assessment=json.loads(p) if p else None,
                             commercial_eligible=False,finance_status="COST_AND_SOURCING_EVIDENCE_REQUIRED") for a,s,p in c.fetchall()]
            week=now.date().isocalendar()
            return dict(base,status="REVIEW_REQUIRED" if any(k!="COMPLETE" for k in ledger) else "RESEARCH_PREVIEW",
                        day=now.date().isoformat(),week=f"{week.year}-W{week.week:02d}",ledger=ledger,candidates=candidates,
                        weekly_summary="CURRENT_CAMPAIGN_SNAPSHOT_ONLY",delivery_status="NOT_SENT")

def _step(ledger,kind,fetch,*,live=False):
    claim=ledger.claim_next(kind,live=live)
    if claim["status"]!="RESERVED": return claim["status"]
    cutoff=ledger.verify_dispatch(claim,live=live)
    if not cutoff:
        ledger.settle(claim["id"],"UNCERTAIN",None,None)
        return "REVIEW_REQUIRED"
    try:
        # A committed reservation precedes every transport attempt. No retries.
        raw=fetch(claim["spec"],cutoff) if live else fetch(claim["spec"])
    except Exception:
        ledger.settle(claim["id"],"UNCERTAIN",None,None)
        return "REVIEW_REQUIRED"
    return ledger.finish(claim,raw,live=live)

def rehearse(ledger,fixture_fetch):
    if type(ledger) is not IntegratedLedger: raise ValueError("INTEGRATED_LEDGER_REQUIRED")
    d=_step(ledger,"finder",fixture_fetch)
    h=_step(ledger,"history",fixture_fetch) if d in ("COMPLETE","BUDGET_BLOCKED","DUPLICATE_BLOCKED") else "NOT_ATTEMPTED"
    return dict(discovery=d,history=h,report=ledger.report(),paid_requests=0,live_enabled=False)

def run_live_day(ledger,key):
    # No release until separately authorized; do not even read DB or secrets.
    if not LIVE_RELEASED:
        return {"status":"LIVE_RELEASE_BLOCKED","provider_requests":0}
    if type(ledger) is not IntegratedLedger or ledger.dialect!="postgres":
        return {"status":"PRODUCTION_LEDGER_REQUIRED","provider_requests":0}
    d=_step(ledger,"finder",lambda spec,cutoff:_exchange(spec,key,deadline=cutoff),live=True)
    h=_step(ledger,"history",lambda spec,cutoff:_exchange(spec,key,deadline=cutoff),live=True) if d in ("COMPLETE","BUDGET_BLOCKED","DUPLICATE_BLOCKED") else "NOT_ATTEMPTED"
    return dict(discovery=d,history=h,report=ledger.report(live=True))
