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

APPROVAL="AUTHORIZE_EXPANDED_UK_SEVEN_DAYS_980_TOKENS"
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
        return execute(ledger,fetch)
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
