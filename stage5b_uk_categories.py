"""Stage 5B: offline UK category policy, never a provider authorization."""
import argparse
import json
import re
import unicodedata
from pathlib import Path

POLICY_VERSION = "5B.1"
MARKET = "UK"
DOMAIN = 2
# Internal taxonomy: these are NOT Amazon browse nodes or Keepa category IDs.
PROPOSED_FAMILIES = {
    "household_accessories": ("cleaning_brush", "cloth_pegs", "nonchemical_cleaning_cloth", "drawer_handle"),
    "office_accessories": ("document_folder", "desk_organiser", "binder_clip", "cable_clip"),
    "storage_accessories": ("drawer_organiser", "storage_basket", "nonfood_storage_box", "wardrobe_divider"),
}
BLOCKED_USE = {"human_ingestion", "animal_ingestion", "food", "drink", "supplement", "medicine"}
DEFERRED_USE = {"cosmetic", "medical", "chemical", "electrical", "battery", "childcare", "toy", "food_contact", "protective_equipment"}
INGESTIBLE_WORDS = re.compile(r"\b(food|edible|supplements?|vitamins?|medicines?|medications?|drinks?|beverages?|gummies|capsules?|tablets?|protein powder|pet treats?|animal feed|tea|coffee|candy|sweets|snacks?|herbal|ingestible|consumable|dog food|cat food)\b")
RISK_WORDS = re.compile(r"\b(batter(?:y|ies)|electric(?:al)?|chemical|detergent|disinfectant|cosmetic|medical|baby|infant|toy|food contact|food grade|safety equipment|ppe|pesticide|bleach|solvent|aerosol|spray|liquid|scented|fragrance|insecticide)\b")
SAFE_TITLE = {
    "cleaning_brush": r"cleaning brushes?|cleaning brush",
    "cloth_pegs": r"cloth(?:es)? pegs?",
    "nonchemical_cleaning_cloth": r"cleaning cloths?",
    "drawer_handle": r"drawer handles?",
    "document_folder": r"document folders?",
    "desk_organiser": r"desk organi[sz]ers?",
    "binder_clip": r"binder clips?",
    "cable_clip": r"cable clips?",
    "drawer_organiser": r"drawer organi[sz]ers?",
    "storage_basket": r"storage baskets?",
    "nonfood_storage_box": r"storage box(?:es)?",
    "wardrobe_divider": r"wardrobe dividers?",
}

def normalized(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 250 or any(unicodedata.category(c).startswith("C") for c in text):
        raise ValueError("INVALID_TEXT")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKC", text).casefold()).split())

def decision(status, reason):
    return {"status": status, "reason": reason, "policy_version": POLICY_VERSION,
            "provider_category_verified": False, "non_ingestible_verified": False,
            "commercial_eligible": False, "live_authorized": False, "purchases_enabled": False}

def screen(row):
    """Only synthetic fixture classifications. Never approve a real product."""
    if not isinstance(row, dict):
        return decision("HOLD", "INVALID_RECORD")
    uses = row.get("intended_uses")
    # Positive explicit ingestion signals always take precedence.
    if row.get("ingestible") is True or (isinstance(uses, list) and any(isinstance(v, str) and v in BLOCKED_USE for v in uses)):
        return decision("EXCLUDED_INGESTIBLE", "INGESTION_DECLARED")
    if row.get("market") != MARKET or type(row.get("domain")) is not int or row["domain"] != DOMAIN:
        return decision("HOLD", "MARKET_UNVERIFIED")
    if row.get("evidence_kind") != "SIMULATED":
        return decision("HOLD", "REAL_EVIDENCE_NOT_SUPPORTED")
    try:
        title = normalized(row.get("title"))
    except ValueError:
        return decision("HOLD", "TITLE_INVALID")
    if INGESTIBLE_WORDS.search(title):
        return decision("HOLD", "POSSIBLE_INGESTIBLE_TITLE")
    if not isinstance(uses, list) or not uses or any(type(v) is not str for v in uses):
        return decision("HOLD", "INTENDED_USE_UNKNOWN")
    if any(v in DEFERRED_USE for v in uses) or RISK_WORDS.search(title):
        return decision("HOLD", "ADDITIONAL_RISK_REVIEW")
    if uses != ["non_ingestible_general_use"] or row.get("ingestible") is not False:
        return decision("HOLD", "NON_INGESTIBLE_STATUS_UNKNOWN")
    category, family = row.get("category"), row.get("family")
    if type(category) is not str or type(family) is not str or family not in PROPOSED_FAMILIES.get(category, ()):
        return decision("HOLD", "CATEGORY_OR_FAMILY_NOT_PROPOSED")
    if re.fullmatch(SAFE_TITLE[family], title) is None:
        return decision("HOLD", "TITLE_REQUIRES_REVIEW")
    if row.get("provider_category_id") is not None:
        return decision("HOLD", "PROVIDER_CATEGORY_ID_UNVERIFIED")
    return decision("OFFLINE_POLICY_MATCH", "FIXTURE_MATCH_ONLY")

def registry():
    return {"policy_version": POLICY_VERSION, "market": MARKET, "keepa_domain": DOMAIN,
            "proposed_internal_families": PROPOSED_FAMILIES,
            "verified_provider_category_ids": [], "approved_for_live_research": [],
            "provider_registration_enabled": False, "live_enabled": False,
            "status": "UNREGISTERED_AWAITING_VERIFICATION"}

def fixture(**updates):
    return dict({"market": MARKET, "domain": DOMAIN, "evidence_kind": "SIMULATED",
                 "category": "storage_accessories", "family": "drawer_organiser",
                 "title": "Drawer organiser", "intended_uses": ["non_ingestible_general_use"],
                 "ingestible": False, "provider_category_id": None}, **updates)

def report():
    cases = {
        "ordinary_storage": fixture(),
        "ordinary_office": fixture(title="Binder clips", category="office_accessories", family="binder_clip"),
        "food": fixture(title="Snack", ingestible=True),
        "pet_feed": fixture(intended_uses=["animal_ingestion"]),
        "uncertain": fixture(ingestible=None),
        "food_container": fixture(title="Food storage box", family="nonfood_storage_box"),
        "battery": fixture(title="Battery powered cleaning brush", category="household_accessories", family="cleaning_brush"),
        "unverified_provider_node": fixture(provider_category_id="123"),
        "real_record": fixture(evidence_kind="PROVIDER_REPORTED_UNVERIFIED"),
    }
    return {"stage": "5B", "status": "OFFLINE_POLICY_READY", "registry": registry(),
            "cases": {name:screen(row) for name,row in cases.items()},
            "provider_requests": 0, "paid_calls": 0, "production_database_writes": 0,
            "emails_sent": 0, "verified_opportunities": 0, "orders_placed": 0,
            "live_enabled": False, "production_ready": False}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(report(), indent=2, sort_keys=True) + "\n")
    print("OFFLINE_POLICY_READY")

if __name__ == "__main__":
    main()
