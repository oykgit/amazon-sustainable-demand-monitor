"""Stage 4B Keepa transport contract. No production entry point is enabled."""
import gzip
import hashlib
import http.client
import io
import json
import re
import ssl
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlencode

HOST = "api.keepa.com"
DOMAIN = 2
RESERVE = 12
MAX_WIRE = 8 * 1024 * 1024
MAX_BODY = 16 * 1024 * 1024
TIMEOUT = 20
ASIN = re.compile(r"[A-Z0-9]{10}")
# Independent Stage 4C release required; environment flags alone cannot unlock.
LIVE_RELEASED = False


class TransportError(Exception):
    """Fixed diagnostic only; never includes request URL, key or response body."""
    def __init__(self, code, actual=None):
        super().__init__(code)
        self.code = code
        self.actual = actual


@dataclass(frozen=True)
class Request:
    kind: str
    category: int = 0
    page: int = 0
    asins: tuple = ()

    def __post_init__(self):
        if self.kind == "finder":
            if (type(self.category) is not int or not 1 <= self.category <= 2**63-1
                or type(self.page) is not int or not 0 <= self.page < 200
                or self.asins != ()):
                raise ValueError("INVALID_FINDER")
        elif self.kind == "history":
            if (self.category != 0 or self.page != 0 or type(self.asins) is not tuple
                or not 1 <= len(self.asins) <= 10
                or any(not isinstance(a,str) or not ASIN.fullmatch(a) for a in self.asins)
                or len(set(self.asins)) != len(self.asins)):
                raise ValueError("INVALID_HISTORY")
            object.__setattr__(self,"asins",tuple(sorted(self.asins)))
        else:
            raise ValueError("INVALID_KIND")

    @property
    def size(self):
        return 50 if self.kind == "finder" else len(self.asins)

    def params(self):
        if self.kind == "finder":
            return "query", {"domain":DOMAIN,"selection":json.dumps({
                "page":self.page,"perPage":50,"rootCategory":[self.category],
                "productType":0,"current_NEW_gte":800,"current_NEW_lte":3500,
                "sort":[["current_SALES","asc"]]},separators=(",",":"))}
        return "product", {"domain":DOMAIN,"asin":",".join(self.asins),
                           "history":1,"days":400,"update":-1}

    @property
    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.params(),sort_keys=True).encode()).hexdigest()


def _unique_pairs(pairs):
    out = {}
    for key,value in pairs:
        if key in out:
            raise ValueError("DUPLICATE_JSON_KEY")
        out[key] = value
    return out


def _invalid_constant(_):
    raise ValueError("NONFINITE_JSON")


def parse(raw, spec):
    """Strict envelope and identity validation; never labels data commercially eligible."""
    try:
        if not isinstance(raw,bytes) or len(raw)>MAX_BODY:
            raise ValueError()
        data = json.loads(raw,object_pairs_hook=_unique_pairs,parse_constant=_invalid_constant)
        if not isinstance(data,dict):
            raise ValueError()
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise TransportError("INVALID_JSON") from None
    actual = data.get("tokensConsumed")
    if type(actual) is not int or not 0 <= actual <= 2**31-1:
        raise TransportError("UNKNOWN_COST")
    if actual > RESERVE:
        raise TransportError("TOKEN_OVERRUN",actual)
    balance = data.get("tokensLeft")
    if type(balance) is not int or not 0 <= balance <= 2**31-1:
        raise TransportError("INVALID_BALANCE",actual)
    if data.get("error") is not None:
        raise TransportError("PROVIDER_ERROR",actual)
    if spec.kind == "finder":
        rows=data.get("asinList")
        total=data.get("totalResults")
        if (not isinstance(rows,list) or len(rows)>50
            or any(not isinstance(a,str) or not ASIN.fullmatch(a) for a in rows)
            or len(set(rows))!=len(rows) or type(total) is not int or total<len(rows)):
            raise TransportError("INVALID_FINDER_RESPONSE",actual)
    else:
        rows=data.get("products")
        if not isinstance(rows,list) or len(rows)>spec.size:
            raise TransportError("INVALID_HISTORY_RESPONSE",actual)
        seen=set()
        for row in rows:
            if (not isinstance(row,dict) or not isinstance(row.get("asin"),str)
                or row["asin"] not in spec.asins or row["asin"] in seen
                or type(row.get("domainId")) is not int or row["domainId"]!=DOMAIN):
                raise TransportError("INVALID_PRODUCT_IDENTITY",actual)
            seen.add(row["asin"])
    return actual,balance,rows


def _exchange(spec, key, *, deadline=None):
    """One direct HTTPS GET. Private primitive; production gate is in run_live."""
    if type(spec) is not Request or not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key):
        raise TransportError("INVALID_REQUEST_OR_CREDENTIAL")
    endpoint,params=spec.params()
    path="/"+endpoint+"?"+urlencode(dict(params,key=key))
    connection=None
    started=time.monotonic()
    try:
        connection=http.client.HTTPSConnection(HOST,443,timeout=TIMEOUT,
                                               context=ssl.create_default_context())
        if deadline is not None:
            # Establish TLS before the final clock check so DNS/connect delay cannot
            # initiate a new HTTP request beyond the approved dispatch deadline.
            connection.connect()
            if datetime.now(timezone.utc)>=deadline or time.monotonic()-started>=TIMEOUT:
                raise TransportError("DISPATCH_WINDOW_CLOSED")
        connection.request("GET",path,headers={"Accept":"application/json",
                                                    "Accept-Encoding":"gzip",
                                                    "Connection":"close"})
        response=connection.getresponse()
        # No redirects or retry; even 429/5xx may represent an uncertain charge.
        if response.status!=200:
            raise TransportError("HTTP_NOT_SUCCESS")
        encoding=(response.getheader("Content-Encoding") or "").strip().lower()
        if encoding not in ("gzip","identity",""):
            raise TransportError("UNSUPPORTED_ENCODING")
        wire=bytearray()
        while True:
            if time.monotonic()-started>=TIMEOUT:
                raise TransportError("TIME_LIMIT")
            chunk=response.read1(min(65536,MAX_WIRE+1-len(wire)))
            if not chunk:
                break
            wire.extend(chunk)
            if len(wire)>MAX_WIRE:
                raise TransportError("WIRE_LIMIT")
        if encoding=="gzip":
            with gzip.GzipFile(fileobj=io.BytesIO(wire)) as f:
                raw=f.read(MAX_BODY+1)
        else:
            raw=bytes(wire)
        if len(raw)>MAX_BODY or time.monotonic()-started>=TIMEOUT:
            raise TransportError("BODY_OR_TIME_LIMIT")
        return raw
    except TransportError:
        raise
    except Exception:
        raise TransportError("TRANSPORT_UNCERTAIN") from None
    finally:
        if connection is not None:
            try: connection.close()
            except Exception: pass


def run_live(*, ledger, spec, key):
    """Hard-disarmed in Stage 4B; no caller flag can start real traffic."""
    if not LIVE_RELEASED:
        return {"status":"LIVE_RELEASE_BLOCKED","provider_requests":0}
    # Kept separate from mock execution so deployed entry points cannot inject
    # a transport or use local fixture storage for provider data.
    from stage4b_ledger import PilotLedger
    if type(ledger) is not PilotLedger or ledger.dialect!="postgres":
        return {"status":"PRODUCTION_LEDGER_REQUIRED","provider_requests":0}
    return _run(ledger,spec,lambda: _exchange(spec,key),live=True)


def _run(ledger,spec,fetch,*,live=False):
    """Internal orchestration; tests pass a fake fetch instead of HTTP."""
    claimed=ledger.claim(spec,live=live)
    if claimed["status"]!="RESERVED":
        return dict(claimed,provider_requests=0)
    eid=claimed["id"]
    actual=None
    try:
        # A committed reservation precedes every attempted fetch.
        actual,balance,rows=parse(fetch(),spec)
    except TransportError as exc:
        state="OVERRUN" if exc.code=="TOKEN_OVERRUN" else "UNCERTAIN"
        ledger.settle(eid,state,exc.actual,None)
        return {"status":state,"provider_requests":int(live)}
    except Exception:
        ledger.settle(eid,"UNCERTAIN",None,None)
        return {"status":"UNCERTAIN","provider_requests":int(live)}
    ledger.settle(eid,"COMPLETE",actual,balance)
    # No raw response is persisted or released to commercial workflows.
    return {"status":"PROVIDER_RESPONSE_UNASSESSED" if live else "MOCK_COMPLETE",
            "provider_requests":int(live),"actual_tokens":actual,
            "result_count":len(rows),"commercial_eligible":False}
