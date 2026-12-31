"""Released production wiring; gated by explicit configuration and database policy."""
import argparse
import os
from expanded_campaign import execute,LIVE_RELEASED
from expanded_campaign_storage import Ledger,read_dashboard
from expanded_campaign_transport import exchange
from expanded_campaign_reporting import send_daily
from stage5p_operations import connection
from expanded_screening_audit import visible_audit
from expanded_commercial_live import analyse
from expanded_commercial_source_operations import preview as source_preview
from expanded_supplier_matching import download_xlsx as supplier_download
from expanded_puckator_feed import download as puckator_download, allowed as puckator_allowed

APPROVAL="AUTHORIZE_EXPANDED_UK_SEVEN_DAYS_980_TOKENS"
PUCKATOR_APPROVAL="AUTHORIZE_PUCKATOR_READ_ONLY_MATCHING_WITHIN_CAMPAIGN"
RETENTION_RELEASED=True
EMAIL_RELEASED=True
OLDER_DISABLED=("STAGE5P_DISCOVERY_ENABLED","STAGE5O_DISCOVERY_ENABLED","STAGE5N_DISCOVERY_ENABLED",
                "STAGE5L_DISCOVERY_ENABLED","STAGE5K_DISCOVERY_ENABLED","STAGE5I_BATCH_ENABLED",
                "STAGE5G_ROOT_ENABLED","STAGE5E_CATEGORY_ENABLED")
RETENTION_REQUIRED=tuple(f"STAGE5{x}_RETENTION_ENABLED" for x in ("E","K","L","N","O","P"))
def run_live(env=None):
    if not LIVE_RELEASED:return "EXPANDED_LIVE_NOT_RELEASED"
    e=os.environ if env is None else env
    if (e.get("EXPANDED_UK_DISCOVERY_ENABLED")!="true" or e.get("EXPANDED_UK_APPROVAL")!=APPROVAL
            or e.get("EXPANDED_UK_RETENTION_ENABLED")!="true"
            or any(e.get(k)!="false" for k in OLDER_DISABLED)
            or any(e.get(k)!="true" for k in RETENTION_REQUIRED)):
        return "DISARMED"
    key=e.get("STAGE5D_KEEPA_API_KEY")
    if not key or not e.get("STAGE5D_LEDGER_URL"):return "CONFIGURATION_REQUIRED"
    try:
        ledger=Ledger(connection(e))
        # Claim fixes the campaign day; transport permits only that day's terms.
        def fetch(request,deadline,gate):
            return exchange(request,key,deadline,gate,ledger.campaign_day)
        if e.get("PUCKATOR_UK_AUTOMATED_MATCHING_ENABLED")=="true":
            if (e.get("PUCKATOR_UK_MATCH_APPROVAL")!=PUCKATOR_APPROVAL or not puckator_allowed(e.get("PUCKATOR_UK_FEED_URL")) or not e.get("PUCKATOR_UK_EMAIL") or not e.get("PUCKATOR_UK_PASSWORD") or not ledger.multi_supplier_ready()):
                return "PUCKATOR_MATCHING_CONFIGURATION_REQUIRED"
            def puckator_fetch():
                return puckator_download(e["PUCKATOR_UK_FEED_URL"],e["PUCKATOR_UK_EMAIL"],e["PUCKATOR_UK_PASSWORD"])
            return execute(ledger,fetch,supplier_fetch=supplier_download,puckator_fetch=puckator_fetch)
        return execute(ledger,fetch,supplier_fetch=supplier_download)
    except Exception:return "EXPANDED_BLOCKED_OR_UNCERTAIN_NO_RETRY"

def purge(env=None):
    if not RETENTION_RELEASED:return "EXPANDED_RETENTION_NOT_RELEASED"
    e=os.environ if env is None else env
    if e.get("EXPANDED_UK_RETENTION_ENABLED")!="true":return "DISARMED"
    try:
        result=Ledger(connection(e)).purge()
        return "EXPANDED_RETENTION_CHECKED" if type(result) is int and result>=0 else "RETENTION_REVIEW_REQUIRED"
    except Exception:return "RETENTION_REVIEW_REQUIRED"

def run_email(env=None):
    if not EMAIL_RELEASED:return "EXPANDED_EMAIL_NOT_RELEASED"
    e=os.environ if env is None else env
    if e.get("EXPANDED_UK_EMAIL_ENABLED")!="true" or e.get("EXPANDED_UK_RETENTION_ENABLED")!="true":return "DISARMED"
    if (e.get("STAGE5P_EMAIL_ENABLED")!="false" or not e.get("BREVO_API_KEY")
            or not e.get("BREVO_SENDER_EMAIL")
            or e.get("REPORT_RECIPIENT_EMAIL","").strip().casefold()!="smartproductmonitor@gmail.com"):
        return "EMAIL_CONFIGURATION_REQUIRED"
    try:
        from brevo_reporting import send_report
        return send_daily(Ledger(connection(e)),send_report,e)
    except Exception:return "EMAIL_UNCONFIRMED_NO_RETRY"

def dashboard(env=None):
    # Reader only; no fallback to owner/ingestion. Uninstalled schema fails closed.
    e=os.environ if env is None else env
    if e.get("EXPANDED_UK_DASHBOARD_ENABLED")!="true":return None
    try:return read_dashboard(connection(e,"DATABASE_READER_URL","monitor_reader"))
    except Exception:return None

def render_workspace(st):
    st.header("Expanded UK automated research")
    st.caption("49 internal search families, including non-ingestible pet accessories. Research only.")
    data=dashboard()
    if not isinstance(data,dict):
        st.info("Expanded campaign not available or not enabled. No provider request was made.")
        return
    st.write("Campaign:",data.get("policy_state","UNKNOWN"))
    st.write("Authorization expires (UTC):",data.get("ends_at"))
    cols=st.columns(3)
    for col,label,key in zip(cols,("Runs reserved","Known charged tokens"),("runs","known_tokens")):
        col.metric(label,data.get(key,0))
    cols[2].metric("Commercial verification","Not enabled")
    st.write("Daily accounting")
    st.dataframe(data.get("history",[]),use_container_width=True,hide_index=True)
    st.write("Search coverage (family and accepted response)")
    st.dataframe(data.get("search_coverage",[]),use_container_width=True,hide_index=True)
    st.write("Current private product screens (expire within two hours)")
    st.caption("Refresh to recheck expiry. Previous rendered rows may remain until refresh.")
    evidence=data.get("evidence",[])
    try:
        audit=visible_audit(evidence)
    except ValueError:
        audit=[]
    st.write("Screening outcome breakdown")
    if audit:
        st.dataframe(audit,use_container_width=True,hide_index=True)
    else:
        st.info("Outcome breakdown unavailable or no currently visible evidence. Expired evidence cannot be reconstructed.")
    st.dataframe(evidence,use_container_width=True,hide_index=True)
    st.subheader("Same-response fee and variant assessment")
    from collections import Counter
    previews=[(r,r.get("commercial_preview")) for r in evidence if isinstance(r,dict) and isinstance(r.get("commercial_preview"),dict)]
    if previews:
        st.write(dict(Counter(p["status"] for _,p in previews)))
        fee_rows=[]
        for r,p in previews:
            if p.get("status")=="INDICATIVE_FEE_SCENARIO":
                fee_rows.append({"ASIN":r["asin"],"Family":r["family"],"Offer count":r["offer_count"],
                    "Scenario sale GBP":p["sale_pence"]/100,"Referral GBP":p["referral_pence"]/100,
                    "Fulfilment GBP":p["fulfilment_pence"]/100,"Max landed GBP":p["max_landed_pence"]/100})
        if fee_rows:
            st.caption("Illustrative 20% VAT and 20% contribution target; 10% + £0.50 other-cost reserve. Fees are provider estimates, not seller-specific quotes. No verified profit or recommendation.")
            st.dataframe(fee_rows,use_container_width=True,hide_index=True)
    else:
        st.info("No current fee or variant preview; unavailable data is not zero.")
    from expanded_supplier_registry import registry
    st.subheader("Supplier integration and reliability evidence")
    st.caption("Registration is not a quality, fulfilment or invoice guarantee. Account-gated sources are not active.")
    st.dataframe(registry(),use_container_width=True,hide_index=True)
    st.subheader("Supplier catalogue and indicative reselling scenarios")
    supplier_rows=[]
    supplier_counts=Counter()
    for r in evidence:
        v=r.get("supplier_preview") if isinstance(r,dict) else None
        if not isinstance(v,dict):continue
        supplier_counts[v["status"]]+=1
        if v["status"] in ("EXACT_GTIN_CATALOGUE_LEAD","INDICATIVE_RESELLING_SCENARIO"):
            item={"ASIN":r["asin"],"Family":r["family"],"Supplier item":v["supplier_item"],"Stock":v["stock"],"MOQ":v["moq"],"Catalogue GBP":v["price_pence"]/100,"Status":v["status"],"Assortment basis":v["assortment"]}
            if v["status"]=="INDICATIVE_RESELLING_SCENARIO":
                item.update({"Trial units":v["quantity"],"Capital EUR scenario":v["capital_eur_cents"]/100,"Landed GBP scenario":v["landed_pence"]/100,"Contribution GBP scenario":v["net_pence"]/100,"ROI scenario %":v["roi_basis_points"]/100})
            supplier_rows.append(item)
    if supplier_counts:st.write(dict(supplier_counts))
    if supplier_rows:
        supplier_rows.sort(key=lambda r:(-r.get("Contribution GBP scenario",-100000),r.get("Capital EUR scenario",100000)))
        st.caption("Exact GTIN catalogue leads from Something Different Wholesale. Assumes catalogue price per single item and UK mainland delivery; illustrative 20% acquisition VAT, £1/unit prep/inbound and €1.25/£ cash stress. Numeric assortment 1 is unverified. Not actual quotations, tax advice, verified profit, or purchase recommendations. Generic/private-label suitability requires a separate manufacturing and IP assessment.")
        st.dataframe(supplier_rows,use_container_width=True,hide_index=True)
    else:st.info("No currently visible supplier matches. No inference about unsearched suppliers.")
    st.subheader("Puckator UK catalogue comparison")
    puckator_rows=[]
    puckator_counts=Counter()
    for r in evidence:
        v=r.get("puckator_preview") if isinstance(r,dict) else None
        if not isinstance(v,dict):continue
        puckator_counts[v["status"]]+=1
        if v["status"]=="EXACT_GTIN_CATALOGUE_LEAD":
            item={"ASIN":r["asin"],"Family":r["family"],"Puckator item":v["supplier_item"],"Puckator catalogue GBP":v["price_pence"]/100,"Stock":v["stock"],"Order increment":v["order_increment"]}
            sdw=r.get("supplier_preview")
            if isinstance(sdw,dict) and sdw.get("status") in ("EXACT_GTIN_CATALOGUE_LEAD","INDICATIVE_RESELLING_SCENARIO"):
                item["SDW catalogue GBP"]=sdw["price_pence"]/100
            puckator_rows.append(item)
    if puckator_counts:st.write(dict(puckator_counts))
    if puckator_rows:
        st.caption("Exact barcode leads only. Prices are catalogue values; pack, VAT basis, MOQ, delivery, marketplace rights and landed costs are not a like-for-like comparison.")
        st.dataframe(puckator_rows,use_container_width=True,hide_index=True)
    else:st.info("No currently visible Puckator catalogue leads. Automated matching may be disabled or evidence expired.")
    st.subheader("Commercial research queue")
    try:
        commercial=analyse(evidence)
    except (ValueError,TypeError,KeyError):
        commercial=None
    if commercial is None:
        st.info("Commercial research queue unavailable: evidence validation failed.")
    elif commercial["research_queue"]:
        st.caption("Ranked research priorities only: listing-level offer counts and indicative sourcing-cost ceilings, not verified profits or recommendations.")
        st.dataframe(commercial["research_queue"],use_container_width=True,hide_index=True)
    elif commercial["commercial_state"]=="NO_PRELIMINARY_CANDIDATES":
        st.info("No currently visible screen has passed preliminary demand. See the outcome breakdown above.")
    else:
        st.info("No currently authorized, unexpired evidence. No conclusion about market demand can be drawn.")
    source=source_preview()
    if isinstance(source,dict):
        st.write("Commercial source session",source.get("state","UNKNOWN"))
        if isinstance(source.get("source_summary"),dict):
            st.caption("Private source evidence, not a supplier quote or commercial recommendation.")
            st.write("ASIN:",source.get("asin"))
            st.json(source["source_summary"])
    st.caption("Verified fees, supplier quotation, tax, safety and IP evidence are required before calculating actual expected profit, ROI or a strategy preference.")
    st.warning("Preliminary rank signals are not actual sales. Supplier, fees, tax, safety and IP verification are not automated. No purchasing instruction.")
    st.write("Email accounting",data.get("email",[]))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--mode",required=True,choices=("live","purge","email"))
    a=p.parse_args()
    result={"live":run_live,"purge":purge,"email":run_email}[a.mode]()
    print(result)
    raise SystemExit(0 if result in ("EXPANDED_PRIVATE_SCREEN_COMPLETE","EXPANDED_RETENTION_CHECKED","EMAIL_ACCEPTED","CLAIM_BLOCKED","EMAIL_NOT_CLAIMED") else 1)
