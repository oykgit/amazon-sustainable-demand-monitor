"""Conservative expanded UK eligibility and existing Stage 5P historical method.

Research only. A preliminary demand result is not compliance, actual sales,
supplier verification, profit, or a recommendation to purchase.
"""
import re
import broad_discovery_plan as plan
from stage5p_operations import hold, historical_screen
from stage5o_product_discovery import RISK

FAMILIES = {f.key: f for day in plan.DAYS for f in day}
# Require all listed concepts in the title. Alternatives are within a concept.
# These are conservative internal search families, not Amazon category IDs.
CONCEPTS = {
    "cleaning_brush": ("cleaning|scrub(?:bing)?", "brush(?:es)?"),
    "document_folder": ("document|paper|office|file", "folders?"),
    "storage_basket": ("storage", "baskets?"),
    "packing_cube": ("packing", "cubes?"),
    "plant_clip": ("plant", "clips?"),
    "mailing_envelope": ("mailing|postal|postage", "envelopes?"),
    "cloth_pegs": ("clothes|laundry", "pegs?"),
    "notebook": ("notebooks?|notepads?",),
    "felt_pad": ("furniture", "felt", "pads?"),
    "drawer_organiser": ("drawer", "organi[sz]ers?|dividers?"),
    "craft_storage": ("craft", "storage|organi[sz]ers?"),
    "sanding_block": ("sanding", "blocks?"),
    "desk_organiser": ("desk", "organi[sz]ers?"),
    "cleaning_cloth": ("cleaning", "cloths?", "microfibre|microfiber"),
    "luggage_tag": ("luggage", "tags?"),
    "plant_label": ("plant", "labels?|markers?"),
    "gift_bag": ("gift", "paper", "bags?"),
    "wardrobe_divider": ("wardrobe|closet", "dividers?"),
    "measuring_ruler": ("rulers?",),
    "binder_clip": ("binder|binding", "clips?"),
    "laundry_bag": ("laundry|washing", "bags?"),
    "drawer_handle": ("drawer|cabinet", "handles?|pulls?"),
    "thread_organiser": ("thread", "organi[sz]ers?|storage"),
    "nonfood_storage_box": ("storage", "box(?:es)?"),
    "clothes_hanger": ("clothes|coat|wardrobe", "hangers?"),
    "pencil_case": ("pencil", "cases?|pouches?"),
    "plant_support": ("plant", "support", "ties?"),
    "shoe_travel_bag": ("shoe", "travel|luggage", "bags?"),
    "gift_tag": ("gift", "tags?"),
    "furniture_protector": ("furniture", "floor", "protectors?|pads?"),
    "shelf_divider": ("shelf|shelves", "dividers?"),
    "document_holder": ("document|paper|file", "holders?"),
    "scrapbook_paper": ("scrapbook(?:ing)?", "paper"),
    "dry_duster": ("duster", "dry|manual"),
    "shoe_organiser": ("shoe", "organi[sz]ers?|storage"),
    "tool_organiser": ("tools?", "organi[sz]ers?|storage"),
    "boot_organiser": ("car|vehicle", "boot|trunk", "organi[sz]ers?|storage"),
    "index_divider": ("index|binder", "dividers?"),
    "picture_frame": ("picture|photo", "frames?"),
    "peg_bag": ("pegs?", "bags?"),
    "sewing_storage": ("sewing", "storage|organi[sz]ers?"),
    "cable_clip": ("cables?|cords?", "clips?"),
    "pet_supply_organiser": ("pet|dog|cat", "accessor(?:y|ies)|supplies", "organi[sz]ers?|storage"),
    "pet_waste_bag_dispenser": ("dog|pet", "waste|poop", "bags?", "dispensers?"),
    "pet_waste_bags": ("dog|pet", "waste|poop", "bags?", "unscented"),
    "pet_hair_remover": ("pet|dog|cat", "hair|fur", "remov(?:al|er)|lint", "rollers?"),
    "pet_litter_mat": ("cat|pet", "litter", "mats?"),
    "pet_bedding_cover": ("pet|dog|cat", "bed(?:ding)?", "covers?"),
    "pet_grooming_brush": ("pet|dog|cat", "grooming", "brush(?:es)?"),
}
assert set(CONCEPTS) == set(FAMILIES)

HOME = {"home & kitchen", "home and kitchen", "home & home improvement", "home storage & organisation"}
OFFICE = {"stationery & office supplies", "office products", "office & school supplies"}
DIY = {"diy & tools", "tools & home improvement"}
GARDEN = {"garden & outdoors", "patio, lawn & garden", "garden & outdoor"}
TRAVEL = {"luggage", "luggage & travel gear", "fashion"}
CRAFT = {"arts, crafts & sewing", "arts & crafts"}
PET = {"pet supplies", "pet accessories"}
ROOTS = {
    "Cleaning": HOME, "Office": OFFICE, "Storage": HOME, "Travel": TRAVEL,
    "Garden": GARDEN, "Packaging": OFFICE | HOME | CRAFT, "Laundry": HOME,
    "Stationery": OFFICE, "Furniture": HOME | DIY, "Craft": CRAFT | OFFICE | HOME,
    "DIY": DIY | HOME, "Home": HOME, "Sewing": CRAFT | HOME,
    "Shoe": HOME | TRAVEL, "Auto storage": {"automotive", "car & motorbike"},
    "Pet accessories": PET | HOME,
}
# These families require further material/intended-use review, even if the
# demand history is good. Discovery is allowed; preliminary acceptance is not.
ADDITIONAL_REVIEW = {
    "pet_waste_bags", "pet_litter_mat", "pet_bedding_cover", "pet_grooming_brush",
    "sanding_block", "picture_frame", "cable_clip",
}
EXTRA_RISK = re.compile(
    r"\b(?:treats?|feeds?|kibble|chews?|supplements?|vitamins?|nutritional|"
    r"consumables?|edibles?|ingest(?:ion|ible)?|flavou?red|scented|perfumed|"
    r"medicated|antibacterial|disinfect(?:ant|ing)?|flea|ticks?|antiparasitic|"
    r"shampoo|conditioner|solvent|adhesive|glue|resin|aerosol|"
    r"mains|usb|charg(?:er|ing)|electronics?|led|heated|"
    r"leash(?:es)?|collars?|harness(?:es)?|restraint|carriers?|muzzles?|"
    r"helmet|protective equipment|safety equipment|load[- ]bearing|"
    r"sharp|blades?|razors?|needles?|glass|fragile|magnets?|"
    r"fire|gas|fuel|brakes?|airbags?|seatbelts?|"
    r"food[- ]contact|drinking|feeding|bowls?|bottles?|"
    r"candy|chocolate|snacks?|meat|fish oil|protein|"
    r"replica|counterfeit|compatible with)\b", re.I)
PET_WORDS = re.compile(r"\b(?:pets?|animals?|dogs?|cats?|canine|feline)\b", re.I)

def identity_code(product, family):
    if family not in FAMILIES:
        return "FAMILY_HOLD"
    if not isinstance(product, dict):
        return "MISSING_PRODUCT"
    p = product
    if (not isinstance(p.get("asin"), str) or not plan.ASIN.fullmatch(p["asin"])
            or type(p.get("domainId")) is not int or p["domainId"] != 2
            or type(p.get("productType")) is not int or p["productType"] != 0):
        return "IDENTITY_HOLD"
    if p.get("isAdultProduct") is not False:
        return "ADULT_STATUS_HOLD"
    if ((p.get("isRedirectASIN") is not None and p.get("isRedirectASIN") is not False)
            or p.get("parentAsin") or p.get("variations")):
        return "VARIANT_OR_REDIRECT_HOLD"
    if p.get("ingredients") or p.get("isHeatSensitive") is True:
        return "RISK_HOLD"
    title, tree, features = p.get("title"), p.get("categoryTree"), p.get("features")
    if (not isinstance(title, str) or not title.strip() or len(title) > 2000
            or type(tree) is not list or not 2 <= len(tree) <= 30
            or not all(type(x) is dict and isinstance(x.get("name"), str)
                       and 0 < len(x["name"].strip()) <= 500 for x in tree)
            or type(features) is not list or not 1 <= len(features) <= 100
            or not all(isinstance(x, str) and 0 < len(x.strip()) <= 3000 for x in features)):
        return "METADATA_HOLD"
    group = FAMILIES[family].group
    if tree[0]["name"].strip().casefold() not in ROOTS[group]:
        return "CATEGORY_REVIEW_HOLD"
    # Never strip specific category labels, only the exact allowed root.
    combined = " ".join([title, *features, *(x["name"] for x in tree[1:])])
    if EXTRA_RISK.search(combined):
        return "RISK_HOLD"
    if group == "Pet accessories":
        # Species labels may be used for these named families only. The existing
        # food, medicine, electrical, toy and other holds remain in force.
        if family == "pet_hair_remover":
            combined = re.sub(r"\b(?:pet|dog|cat)\s+(?:hair|fur)\b", "pet fur", combined, flags=re.I)
        combined = PET_WORDS.sub("", combined)
    elif PET_WORDS.search(combined):
        return "RISK_HOLD"
    if RISK.search(combined):
        return "RISK_HOLD"
    if not all(re.search(r"\b(?:" + c.strip() + r")\b", title, re.I) for c in CONCEPTS[family]):
        return "FAMILY_HOLD"
    if family == "pet_hair_remover" and not re.search(r"\b(?:furniture|sofa|carpet|upholstery|clothes|fabric|household)\b", title, re.I):
        return "CATEGORY_REVIEW_HOLD"
    if family == "pet_waste_bags" and re.search(r"\bdispenser\b", title, re.I):
        return "FAMILY_HOLD"
    if family in ADDITIONAL_REVIEW:
        return "MATERIAL_OR_USE_REVIEW_HOLD"
    return None

def screen(product, family, now):
    code = identity_code(product, family)
    if code:
        return hold(family, code)
    return historical_screen(product, family, now)
