"""Offline-only root response diagnostics. No live command or raw input CLI."""
import argparse
import copy
import json
from pathlib import Path

from stage5c_uk_mapping import ROOT_NAMES, node_map, parse
from stage5f_diagnostics import SyntheticResponse, diagnose, _decode, _fixture_bytes

LIVE_RELEASED = False
ROOT_STAGE_REASONS = frozenset({
    "INVALID_ROOT_RESPONSE", "INSUFFICIENT_SECOND_REQUEST_BALANCE", "ENVELOPE_ACCEPTED",
})

def assess(response):
    """Fixed diagnostic codes only; never returns names, IDs, raw bodies or balance."""
    legacy = diagnose(response, "root")
    result = {
        "legacy_reason": legacy,
        "structure": "NOT_ESTABLISHED",
        "target": "NOT_ESTABLISHED",
        "root_diagnostic": "HOLD",
        "findings": [],
        "legacy_two_request_gate_passed": legacy == "ENVELOPE_ACCEPTED",
        "registry_approved": False,
        "live_enabled": False,
    }
    # Reuse the established transport, size, strict JSON, market, token and
    # placeholder checks. Never reinterpret an earlier integrity failure.
    if legacy not in ROOT_STAGE_REASONS:
        return result
    try:
        raw, status = _decode(response)
        if status != "DECODED":
            return result
        doc = parse(raw)
        roots = node_map(doc.get("categories"))
        balance = doc.get("tokensLeft")
        if type(balance) is not int or balance < 0:
            return result
        if not roots:
            result["structure"] = "ROOT_LIST_EMPTY"
            result["findings"].append("ROOT_LIST_EMPTY")
        elif any(n["parent"] != 0 for n in roots.values()):
            result["structure"] = "NON_ROOT_NODE_PRESENT"
            result["findings"].append("NON_ROOT_NODE_PRESENT")
        else:
            result["structure"] = "ROOT_LIST_STRUCTURALLY_VALID"
        # Only true roots can satisfy the policy. Don't promote a nonroot
        # with a matching name. Empty lists provide no target evidence.
        if roots:
            matching = [n for n in roots.values()
                        if n["parent"] == 0 and n["name"] in ROOT_NAMES]
            if not matching:
                result["target"] = "EXPECTED_ROOT_NAME_ABSENT"
                result["findings"].append("EXPECTED_ROOT_NAME_ABSENT")
            elif not any(n["isBrowseNode"] for n in matching):
                result["target"] = "EXPECTED_ROOT_NOT_BROWSE"
                result["findings"].append("EXPECTED_ROOT_NOT_BROWSE")
            else:
                result["target"] = "EXPECTED_ROOT_BROWSE_PRESENT"
        if balance == 0:
            result["findings"].append("NO_BALANCE_FOR_FOLLOWUP")
        if (result["structure"] == "ROOT_LIST_STRUCTURALLY_VALID"
                and result["target"] == "EXPECTED_ROOT_BROWSE_PRESENT"):
            # This is only an offline assessment of a root-only response.
            # A second request is neither required nor authorized here.
            result["root_diagnostic"] = "ROOT_CONTRACT_AND_TARGET_MATCH_REVIEW_ONLY"
        # The old gate must agree with the new independent checks plus the
        # historic extra-token requirement. Fail closed on any disagreement.
        expected = (result["root_diagnostic"] != "HOLD" and balance >= 1)
        if expected != result["legacy_two_request_gate_passed"]:
            raise ValueError("GATE_DISAGREEMENT")
        return result
    except Exception:
        return {
            **result, "structure": "NOT_ESTABLISHED", "target": "NOT_ESTABLISHED",
            "root_diagnostic": "HOLD", "findings": ["INTERNAL_REVIEW_REQUIRED"],
            "legacy_two_request_gate_passed": False,
        }

def sample_cases():
    root, _ = _fixture_bytes()
    base = json.loads(root)
    def variant(**changes):
        doc = copy.deepcopy(base)
        node = next(iter(doc["categories"].values()))
        node.update(changes)
        return doc
    cases = {
        "accepted": base,
        "empty": {**base, "categories": {}},
        "nonroot": variant(parent=1234),
        "unexpected_label": variant(name="Synthetic Alternate Label"),
        "nonbrowse": variant(isBrowseNode=False),
        "mixed": variant(parent=1234, isBrowseNode=False),
        "wrong_market": variant(domainId=1),
        "no_followup_balance": {**base, "tokensLeft": 0},
        "invalid_balance": {**base, "tokensLeft": -1},
        "invalid_cost": {**base, "tokensConsumed": 2},
    }
    return {k:SyntheticResponse(body=json.dumps(v).encode()) for k,v in cases.items()}

def report():
    cases = {k:assess(v) for k,v in sample_cases().items()}
    assert cases["accepted"]["legacy_two_request_gate_passed"]
    assert cases["no_followup_balance"]["root_diagnostic"] == "ROOT_CONTRACT_AND_TARGET_MATCH_REVIEW_ONLY"
    assert not cases["no_followup_balance"]["legacy_two_request_gate_passed"]
    assert all(v["root_diagnostic"] == "HOLD" for k,v in cases.items()
               if k not in ("accepted", "no_followup_balance"))
    assert not any(v["registry_approved"] or v["live_enabled"] for v in cases.values())
    return {
        "stage":"5H", "status":"OFFLINE_ROOT_VALIDATION_READY_LIVE_NOT_AUTHORIZED",
        "evidence_kind":"SYNTHETIC_ONLY",
        "previous_failure_cause":"UNDETERMINED_NO_RAW_RESPONSE_RETAINED",
        "cases":cases, "provider_requests":0, "paid_calls":0,
        "production_database_writes":0, "prior_attempt_reset":False,
        "production_ready":False, "live_enabled":False,
        "category_registration_enabled":False, "commercial_research_enabled":False,
        "purchases_enabled":False,
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = report()
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print(result["status"])
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
