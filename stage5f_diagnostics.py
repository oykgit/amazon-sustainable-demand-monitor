"""Offline-only Keepa category diagnostic rehearsal. No live route or credentials."""
import argparse
import gzip
import io
import json
from dataclasses import dataclass
from pathlib import Path

from stage5c_uk_mapping import parse, fixture
from stage5d_commissioning import check_envelope, params, MAX_BODY, MAX_WIRE, Blocked
from stage5e_activation import MockLedger, _run

LIVE_RELEASED = False
HTTP_CODES = {
    400: "HTTP_BAD_REQUEST", 401: "HTTP_UNAUTHORIZED",
    402: "HTTP_ACCESS_NOT_GRANTED", 403: "HTTP_FORBIDDEN",
    405: "HTTP_PARAMETER_OR_METHOD_REJECTED", 408: "HTTP_TIMEOUT",
    429: "HTTP_TOKENS_OR_RATE_LIMIT", 500: "HTTP_PROVIDER_ERROR",
    502: "HTTP_GATEWAY_ERROR", 503: "HTTP_UNAVAILABLE", 504: "HTTP_GATEWAY_TIMEOUT",
}
KNOWN_REASONS = frozenset({
    "INVALID_RESPONSE_SIZE", "DUPLICATE_JSON_KEY", "NONFINITE_JSON",
    "INVALID_RESPONSE", "TOKEN_ACCOUNTING_UNEXPECTED", "INVALID_CATEGORY_MAP",
    "INVALID_CATEGORY_IDENTITY", "WRONG_MARKET", "INVALID_PARENT",
    "INVALID_NAME", "INVALID_BROWSE_FLAG", "INVALID_CHILDREN",
    "BALANCE_UNKNOWN_OR_NEGATIVE", "INVALID_ROOT_RESPONSE",
    "INSUFFICIENT_SECOND_REQUEST_BALANCE", "UNEXPECTED_CATEGORY",
})
TRANSPORT_FAILURES = frozenset({
    "DNS_FAILURE", "TLS_FAILURE", "CONNECT_TIMEOUT", "READ_TIMEOUT",
    "CONNECTION_RESET", "DISPATCH_BLOCKED", "TRANSPORT_UNCERTAIN",
})
BLANK_ID = 2**63 - 1

@dataclass(frozen=True)
class SyntheticResponse:
    status: int = 200
    encoding: str = "identity"
    body: bytes = b""
    transport_failure: str | None = None

def _safe_error(exc):
    if isinstance(exc, json.JSONDecodeError):
        return "INVALID_JSON"
    if isinstance(exc, UnicodeError):
        return "INVALID_TEXT_ENCODING"
    if len(exc.args)==1 and type(exc.args[0]) is str and exc.args[0] in KNOWN_REASONS:
        return exc.args[0]
    return "UNKNOWN_VALIDATION_FAILURE"

def _decode(response):
    """Bounded decoding of supplied synthetic bytes, not an HTTP client."""
    if type(response.body) is not bytes or len(response.body)>MAX_WIRE:
        return None, "WIRE_LIMIT_OR_INVALID_TYPE"
    enc=response.encoding
    if enc in ("identity", ""):
        raw=response.body
    elif enc=="gzip":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(response.body)) as stream:
                raw=stream.read(MAX_BODY+1)
        except (OSError, EOFError, ValueError):
            return None, "GZIP_DECODE_FAILURE"
        except Exception:
            return None, "GZIP_DECODE_FAILURE"
    else:
        return None, "UNSUPPORTED_ENCODING"
    if len(raw)>MAX_BODY:
        return None, "DECOMPRESSED_BODY_LIMIT"
    return raw, "DECODED"

def diagnose(response, kind):
    """Return a fixed diagnostic code, never a request URL, payload, exception or key."""
    if kind not in ("root", "batch"):
        return "INVALID_REQUEST_KIND"
    if not isinstance(response, SyntheticResponse):
        return "INVALID_SYNTHETIC_INPUT"
    if response.transport_failure is not None:
        return (response.transport_failure if type(response.transport_failure) is str
                and response.transport_failure in TRANSPORT_FAILURES else "TRANSPORT_UNCERTAIN")
    if type(response.status) is not int:
        return "INVALID_HTTP_STATUS"
    if response.status != 200:
        return HTTP_CODES.get(response.status, "HTTP_OTHER_NON_SUCCESS")
    raw, status=_decode(response)
    if raw is None:
        return status
    try:
        # Distinguish documented blank-category placeholder without changing the existing
        # validator or treating it as a valid commercial category.
        doc=parse(raw)
        maps=[doc.get("categories")]
        if kind=="batch": maps.append(doc.get("categoryParents"))
        if any(isinstance(m,dict) and str(BLANK_ID) in m for m in maps):
            return "BLANK_CATEGORY_PLACEHOLDER_REVIEW"
        check_envelope(raw,kind)
        return "ENVELOPE_ACCEPTED"
    except (ValueError,TypeError,UnicodeError,Blocked,RecursionError) as exc:
        return _safe_error(exc)
    except Exception:
        return "UNKNOWN_VALIDATION_FAILURE"

def _fixture_bytes():
    r,b=fixture()
    r["tokensLeft"]=100; b["tokensLeft"]=99
    return json.dumps(r).encode(),json.dumps(b).encode()

def simulate(root, batch):
    """Uses the unchanged Stage 5E orchestrator with an in-memory ledger only."""
    ledger=MockLedger()
    trace=[]
    def fake_fetch(kind,deadline,dispatch_check):
        chosen=root if kind=="root" else batch
        if not dispatch_check():
            trace.append({"step":kind,"reason":"DISPATCH_BLOCKED"})
            raise Blocked("SYNTHETIC_BLOCK")
        code=diagnose(chosen,kind)
        trace.append({"step":kind,"reason":code})
        if code!="ENVELOPE_ACCEPTED":
            raise Blocked("SYNTHETIC_BLOCK")
        raw, status=_decode(chosen)
        if status!="DECODED": raise Blocked("SYNTHETIC_BLOCK")
        return raw
    first=_run(ledger,fake_fetch,simulated=True)
    count=len(trace)
    replay=_run(ledger,fake_fetch,simulated=True)
    # No raw response, category metadata, balances or provider identifiers are emitted.
    return {"status":first["status"],"trace":trace,"replay_status":replay["status"],
            "replay_new_fetches":len(trace)-count,
            "private_evidence_created_in_memory":ledger.evidence is not None,
            "provider_requests":0,"production_database_writes":0,"registry_approved":False}

def report():
    root,batch=_fixture_bytes()
    good_root=SyntheticResponse(body=root)
    good_batch=SyntheticResponse(body=batch)
    cases={
        "baseline":simulate(good_root,good_batch),
        "root_http_access":simulate(SyntheticResponse(status=402),good_batch),
        "root_http_bad_parameter":simulate(SyntheticResponse(status=405),good_batch),
        "root_timeout":simulate(SyntheticResponse(transport_failure="READ_TIMEOUT"),good_batch),
        "root_bad_json":simulate(SyntheticResponse(body=b'not JSON'),good_batch),
        "batch_tokens":simulate(good_root,SyntheticResponse(status=429)),
        "gzip":simulate(SyntheticResponse(encoding="gzip",body=gzip.compress(root)),good_batch),
    }
    assert cases["baseline"]["status"]=="MOCK_PRIVATE_EVIDENCE_READY"
    assert cases["gzip"]["status"]=="MOCK_PRIVATE_EVIDENCE_READY"
    assert all(v["replay_status"]=="CLAIM_BLOCKED" and v["replay_new_fetches"]==0 for v in cases.values())
    assert all(v["status"]=="UNCERTAIN_OR_BLOCKED_NO_RETRY" for k,v in cases.items() if k not in ("baseline","gzip"))
    return {"stage":"5F","status":"OFFLINE_DIAGNOSTIC_READY_RECOVERY_NOT_AUTHORIZED",
            "contract":{"root_params":params("root"),"batch_params":params("batch"),
                        "documented_max_tokens":2},
            "cases":cases,"evidence_kind":"SYNTHETIC_ONLY",
            "original_failure_cause":"UNDETERMINED",
            "prior_attempt_reset":False,"live_enabled":False,"production_ready":False,
            "provider_requests":0,"paid_calls":0,"production_database_writes":0,
            "category_registration_enabled":False,"commercial_research_enabled":False,
            "purchases_enabled":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(report(),indent=2,sort_keys=True)+"\n")
    print("OFFLINE_DIAGNOSTIC_READY_RECOVERY_NOT_AUTHORIZED")
    return 0

if __name__=="__main__": raise SystemExit(main())
