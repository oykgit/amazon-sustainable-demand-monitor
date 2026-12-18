# Stage 5C — UK category verification and provider mapping, offline preparation

Add four files at their packaged paths on main. Existing Stage 5B must be installed.
No existing files replaced. Run the new manual workflow. Expected: Stage 5B 34 tests,
Stage 5C 32 tests, STAGE4C_LIVE_LATCH_DISARMED, and
OFFLINE_MAPPING_READY_PROVIDER_VERIFICATION_PENDING. Inspect all job steps; download
stage5c-category-mapping-evidence.

## Real research versus simulated verification
Five candidate IDs were located in public third-party UK browse-directory pages.
The source URLs, dates, source grade, labels and provisional parent IDs are carried
in the registry. Seven families remain unmapped. In particular 560800 is blocked:
the directory index labels it both electronics and office supplies, while the
detail page identifies electronics. See
https://www.commercedna.com/amazon.co.uk/explore.node and
https://www.commercedna.com/amazon.co.uk/browseNodeLookup/560800.html.
No third-party ID or path counts as verified Keepa evidence. Candidate mappings are
not guaranteed one-to-one product classifications; even storage boxes could be
food-contact products and shelf dividers may not be wardrobe-specific.

Official Keepa docs consulted 2026-12-18:
https://keepa.com/api-docs/category-lookup.html
https://keepa.com/api-docs/category-object.html
https://keepa.com/api-docs/product-finder.html
https://keepa.com/api-docs/plans-tokens.html

Category Lookup supports UK domain 2, root lookup ID 0, and a batch of up to ten
IDs with parent information. The two proposed requests would cost two tokens
under the current documented model; neither is authorized or executed here.
Category Tree on the public Keepa web site redirected to a Pro subscription
screen; the site distinguishes Pro from the separate API subscription.
Product Finder uses rootCategory for root nodes and categories_include for directly
listed subcategory products. Never substitute a subcategory ID into rootCategory.
Existing Stage 4C finder is root-only and is unchanged. Before release it needs a
reviewed integration supporting the actual verified leaf and root mapping.

This package uses a strict offline validator for supplied synthetic bytes, not a
network client. Fixture IDs for the root/topology are fabricated and explicitly
never registered. The checks cover map identity, domain, name, parent, browse flag,
leaf scope, ancestor chain, root list and child links, conflicts, malformed input
and token accounting. The hash is integrity evidence, not proof of provider origin.
No live evidence ingestion, automatic approval or persistence is implemented.
A missing or changed category requires review rather than silently accepting it.
Raw provider payload retention is not authorized by this package.

Next: separately authorize a bounded authenticated lookup using an API-capable
Keepa plan; integrate a reviewed transport and durable reservation/replay controls,
verify the terms/retention, then audit returned metadata before registry approval.
No live research, paid requests, provider credentials, database writes, emails
or purchases in this package. Existing Stage 5A email uncertainty remains separate.
