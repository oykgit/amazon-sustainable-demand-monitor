"""Offline-only Amazon UK expansion planner. No network, DB, email, or credentials.
Search and detail costs are estimates from the accepted Stage 5P contract only.
This module is not a live authorization and must not be used as one.
"""
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class Family:
    group: str
    key: str
    term: str

# Mixed departments each day. Internal search families, not Amazon taxonomy IDs.
DAYS = (
    (Family("Cleaning", "cleaning_brush", "manual household cleaning brush"),
     Family("Office", "document_folder", "office document folder"),
     Family("Storage", "storage_basket", "household storage basket"),
     Family("Travel", "packing_cube", "luggage packing cube"),
     Family("Garden", "plant_clip", "garden plant support clip"),
     Family("Packaging", "mailing_envelope", "paper mailing envelope")),
    (Family("Laundry", "cloth_pegs", "clothes pegs"),
     Family("Stationery", "notebook", "plain office notebook"),
     Family("Furniture", "felt_pad", "furniture felt pads"),
     Family("Storage", "drawer_organiser", "drawer organiser"),
     Family("Craft", "craft_storage", "craft supply storage organiser"),
     Family("DIY", "sanding_block", "manual sanding block")),
    (Family("Office", "desk_organiser", "desk stationery organiser"),
     Family("Cleaning", "cleaning_cloth", "dry microfiber household cleaning cloth"),
     Family("Travel", "luggage_tag", "luggage identification tag"),
     Family("Garden", "plant_label", "garden plant labels"),
     Family("Packaging", "gift_bag", "paper gift bags"),
     Family("Home", "wardrobe_divider", "wardrobe clothes dividers")),
    (Family("DIY", "measuring_ruler", "manual measuring ruler"),
     Family("Office", "binder_clip", "office binder clips"),
     Family("Laundry", "laundry_bag", "mesh laundry washing bag"),
     Family("Furniture", "drawer_handle", "cabinet drawer handle"),
     Family("Sewing", "thread_organiser", "sewing thread organiser"),
     Family("Storage", "nonfood_storage_box", "household non food storage box")),
    (Family("Home", "clothes_hanger", "wardrobe clothes hanger"),
     Family("Stationery", "pencil_case", "stationery pencil case"),
     Family("Garden", "plant_support", "garden plant support ties"),
     Family("Travel", "shoe_travel_bag", "travel shoe storage bag"),
     Family("Packaging", "gift_tag", "blank paper gift tags"),
     Family("Furniture", "furniture_protector", "furniture floor protector pads")),
    (Family("Home", "shelf_divider", "wardrobe shelf divider"),
     Family("Office", "document_holder", "office document holder"),
     Family("Craft", "scrapbook_paper", "plain scrapbook craft paper"),
     Family("Cleaning", "dry_duster", "manual dry household duster"),
     Family("Shoe", "shoe_organiser", "wardrobe shoe storage organiser"),
     Family("DIY", "tool_organiser", "non electrical hand tool storage organiser")),
    (Family("Auto storage", "boot_organiser", "car boot storage organiser"),
     Family("Stationery", "index_divider", "ring binder index dividers"),
     Family("Home", "picture_frame", "lightweight picture frame"),
     Family("Laundry", "peg_bag", "clothes peg storage bag"),
     Family("Sewing", "sewing_storage", "sewing accessory storage box"),
     Family("Office", "cable_clip", "non powered desk cable organiser clip")),
)

PET_FAMILIES = (
    Family("Pet accessories", "pet_supply_organiser", "pet accessory storage organiser"),
    Family("Pet accessories", "pet_waste_bag_dispenser", "dog waste bag dispenser"),
    Family("Pet accessories", "pet_waste_bags", "unscented dog waste bags"),
    Family("Pet accessories", "pet_hair_remover", "manual household pet hair removal roller"),
    Family("Pet accessories", "pet_litter_mat", "cat litter tray mat"),
    Family("Pet accessories", "pet_bedding_cover", "washable pet bedding cover"),
    Family("Pet accessories", "pet_grooming_brush", "manual pet grooming brush"),
)
# Candidate search terms only. Animal-contact materials and intended use require
# independent eligibility review; do not override the existing live pet hold.
DAYS = tuple(day + (pet,) for day, pet in zip(DAYS, PET_FAMILIES, strict=True))

MARKET_DOMAIN = 2
SEARCH_COST = 10
DETAIL_COST = 1
SEARCH_LIMIT = 20
DETAILS_PER_FAMILY = 10
BATCH_LIMIT = 6  # already verified in 5P; do not assume larger API batch support
MAX_DAILY_TOKENS = 140
MAX_DAILY_REQUESTS = 19
MAX_CAMPAIGN_TOKENS = 980
MAX_CAMPAIGN_REQUESTS = 133
ASIN = re.compile(r"[A-Z0-9]{10}")

def families(day):
    if type(day) is not int or not 1 <= day <= len(DAYS):
        raise ValueError("day must be 1..7")
    return DAYS[day - 1]

def search_plan(day):
    return [{"family": f.key, "group": f.group, "endpoint": "/search",
             "params": {"domain": MARKET_DOMAIN, "type": "product", "term": f.term, "asins-only": 1},
             "planned_tokens": SEARCH_COST} for f in families(day)]

def detail_plan(day, results):
    """Validate all seven search lists; deduplicate within a UTC day; no I/O."""
    fs = families(day)
    if type(results) is not dict or set(results) != {f.key for f in fs}:
        raise ValueError("missing or unexpected family")
    assigned = {}
    for f in fs:
        returned = results[f.key]
        if (type(returned) is not list or len(returned) > SEARCH_LIMIT
                or any(type(a) is not str or ASIN.fullmatch(a) is None for a in returned)
                or len(set(returned)) != len(returned)):
            raise ValueError("invalid search envelope")
        selected = [a for a in returned if a not in assigned][:DETAILS_PER_FAMILY]
        assigned.update({a: f.key for a in selected})
    ids = list(assigned)
    batches = []
    for i in range(0, len(ids), BATCH_LIMIT):
        chunk = ids[i:i+BATCH_LIMIT]
        batches.append({"endpoint": "/product",
                        "params": {"domain": MARKET_DOMAIN, "asin": ",".join(chunk),
                                   "history": 1, "days": 400, "stats": 365, "update": 48},
                        "planned_tokens": len(chunk) * DETAIL_COST})
    requests = len(fs) + len(batches)
    tokens = len(fs) * SEARCH_COST + len(ids) * DETAIL_COST
    if requests > MAX_DAILY_REQUESTS or tokens > MAX_DAILY_TOKENS:
        raise ValueError("offline plan exceeds budget")
    return {"assigned_families": assigned, "batches": batches,
            "planned_requests": requests, "planned_tokens": tokens,
            "live_authorized": False, "commercial_eligible": False}

def summary():
    return {"market": "UK", "families": sum(map(len, DAYS)),
            "groups": sorted({f.group for day in DAYS for f in day}),
            "days": len(DAYS), "max_daily_screens": DETAILS_PER_FAMILY * len(DAYS[0]),
            "max_campaign_screens": DETAILS_PER_FAMILY * sum(map(len, DAYS)),
            "max_daily_tokens": MAX_DAILY_TOKENS,
            "max_campaign_tokens": MAX_CAMPAIGN_TOKENS,
            "max_daily_requests": MAX_DAILY_REQUESTS,
            "max_campaign_requests": MAX_CAMPAIGN_REQUESTS,
            "live_authorized": False, "provider_calls": 0}
if __name__ == "__main__":
    import json
    print(json.dumps(summary(), indent=2))
