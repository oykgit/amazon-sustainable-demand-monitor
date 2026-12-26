import io
import streamlit as st
from phase51a_auth import require_login

st.set_page_config(page_title='Amazon Sustainable Demand Monitor V2.0 repair',page_icon='📦',layout='wide')
if not require_login(st):
    st.stop()

from provider_readiness import readiness
from historical_evidence import analyse as analyse_historical_evidence, REQUIRED as HISTORICAL_FIELDS
from keepa_normalizer import normalize as normalize_keepa
from keepa_evidence_bridge import assess_keepa_payload
import pandas as pd
from engine import evaluate, REQUIRED
from demand_history import analyse_history
from profitability import calculate, screen
from competition import assess_competition, REQUIRED_COMPETITION
from pathlib import Path
from collector import validate
from audit import inspect_stored, inspect
from product_catalogue import lookup_barcode
from catalogue_sources import lookup_product, observation, merge_observations, FIELDS, validate_barcode
from api_diagnostics import check_provider, CatalogueConnectionError
from provider_guard import ProviderGuard
from persistent_store import configured as database_configured, save_observations, load_observations
from database_verification import verify_database, is_test_record
from research_history import manual_observation, timeline
from asin_research import make_observation as make_asin_observation, asin_url
from asin_store import save_asin_observations, load_asin_observations
from price_history import build_snapshot, save_snapshot, load_snapshots
from opportunity_score import compare_snapshots
from evidence_audit import audit_snapshots
from research_watchlist import validate_entry, upsert_entry, load_entries, watchlist_status
from scheduled_review import build_report
from controlled_collection import inspect_csv, COLUMNS
from controlled_ingestion import prepare_feed, ingest_approved_feed
from authorized_provider import collect as preview_authorized_provider
from openlibrary_catalogue import preview as preview_openlibrary
from general_catalogue import preview as preview_general_catalogue, PROVIDERS as GENERAL_PROVIDERS
from upc_provider import lookup as upc_lookup, ProviderFailure as UPCProviderFailure
from interest_store import save_interest, load_interest, validate_interest
from consolidated_assessment import consolidate
from brevo_reporting import configuration_status
from render_email_guard import authorized, verify, ready, send_test
from dashboard_commercial import load_dashboard, display_rows
from neon_readiness import read_interest_summary
from free_sources import (RANK_FIELDS,TREND_FIELDS,import_rank_snapshots,rank_summary,
                          import_search_interest,search_interest_summary)

st.title('📦 Amazon Sustainable Demand Monitor')
st.caption('V2.0 repair • demand intelligence & profitability scenarios • UK & Ireland • No orders or purchases')
st.warning('No live Amazon API. Free catalogue lookups do not establish Amazon sales or prices. Legacy scheduled CSV collection requires an authorised feed. The separate Stage 5P UK Keepa workflow requires a bounded campaign authorization. Amazon sales volumes are NOT known. No purchase recommendations from rankings or search interest alone.')
NAVIGATION = [
    'Overview', '12-month research', 'Amazon rank snapshots', 'External search interest',
    'Stored observations', 'Data readiness', 'Product catalogue', 'Free data integration', 'Demand intelligence',
    'Profitability scenarios', 'ASIN price tracking', 'ASIN research comparison', 'Evidence quality audit', 'Research watchlist', 'Scheduled review audit', 'Controlled collection preview', 'Controlled Neon ingestion', 'Authorized provider preview', 'Open Library book catalogue', 'General product catalogue', 'UPCitemdb provider preview', 'Competition analysis', 'Method & safeguards'
]
st.markdown("""<style>
.st-key-phase50f_native_nav button {background:#163d65!important;color:#fff!important;border:2px solid #d5a44b!important;font-weight:750;min-height:3rem}
.st-key-phase50f_native_nav button:hover {background:#255e95!important;color:#fff!important}
.st-key-phase512_native_nav button {background:#165a50!important;color:#fff!important;border:2px solid #d5a44b!important;font-weight:750;min-height:3rem}
.st-key-phase512_native_nav button:hover {background:#218373!important;color:#fff!important}
/* Three always-visible navigation bands, 2 rows x 4 columns each. */
.st-key-primary_navigation [data-testid="stButton"] button {background:#163d65;color:#fff;border:1px solid #27639b;font-weight:750;min-height:3.6rem;white-space:normal;line-height:1.2}
.st-key-primary_navigation [data-testid="stButton"] button:hover {background:#255e95;color:#fff}
.st-key-secondary_navigation [data-testid="stButton"] button {background:#165a50;color:#fff;border:1px solid #258979;font-weight:750;min-height:3.6rem;white-space:normal;line-height:1.2}
.st-key-secondary_navigation [data-testid="stButton"] button:hover {background:#218373;color:#fff}
.st-key-tertiary_navigation [data-testid="stButton"] button {background:#70421b;color:#fff;border:1px solid #9a6739;font-weight:750;min-height:3.6rem;white-space:normal;line-height:1.2}
.st-key-tertiary_navigation [data-testid="stButton"] button:hover {background:#955c2a;color:#fff}
</style>""", unsafe_allow_html=True)

# Every workspace is visible: three bands of eight buttons, no pagination.
ALL_WORKSPACES = NAVIGATION + ['Commercial provider readiness']
assert len(ALL_WORKSPACES) == 24 and len(set(ALL_WORKSPACES)) == 24
PRIMARY_NAV = ALL_WORKSPACES[:8]
SECONDARY_NAV = ALL_WORKSPACES[8:16]
TERTIARY_NAV = ALL_WORKSPACES[16:]
if 'v122_page' not in st.session_state:
    st.session_state.v122_page = 'Overview'

def navigation_band(items, label, key):
    st.markdown(f'**{label}**')
    with st.container(key=key):
        for row_start in (0, 4):
            cols = st.columns(4)
            for j, item in enumerate(items[row_start:row_start+4]):
                with cols[j]:
                    selected = item == st.session_state.v122_page
                    if st.button(('● ' if selected else '') + item, key=f'{key}_{item}', use_container_width=True):
                        st.session_state.v122_page = item
                        st.rerun()

navigation_band(PRIMARY_NAV, 'RESEARCH & CATALOGUE', 'primary_navigation')
with st.expander('Research settings (budget and marketplaces)', expanded=False):
    budget = st.slider('Reselling budget (€)', 500, 1000, 750, 50)
    markets = st.multiselect('Market', ['UK', 'IE'], default=['UK', 'IE'])
    st.caption('Amounts are EUR. UK prices require documented conversion. Operator-attested evidence is not independently verified.')

st.divider()
navigation_band(SECONDARY_NAV, 'DEMAND & EVIDENCE', 'secondary_navigation')
st.divider()
navigation_band(TERTIARY_NAV, 'PROVIDERS & SAFEGUARDS', 'tertiary_navigation')
# Phase 5.0F: separate protected workspace; existing 24 workspaces unchanged.
if st.button('Commercial intelligence (Phase 5.0)', key='phase50f_native_nav', use_container_width=True):
    st.session_state.v122_page = 'Commercial intelligence (Phase 5.0)'
    st.rerun()
# Phase 5.12: protected, independent offline lifecycle intelligence workspace.
if st.button('Integrated intelligence (Phase 5.12)', key='phase512_native_nav', use_container_width=True):
    st.session_state.v122_page = 'Integrated intelligence (Phase 5.12)'
    st.rerun()
if st.button('Controlled UK research pilot (Stage 4)', key='stage4_native_nav', use_container_width=True):
    st.session_state.v122_page = 'Controlled UK research pilot (Stage 4)'
    st.rerun()
if st.button('Automated UK research (Stage 5P)', key='stage5p_native_nav', use_container_width=True):
    st.session_state.v122_page = 'Automated UK research (Stage 5P)'
    st.rerun()
if st.button('Expanded UK automated research', key='expanded_uk_native_nav', use_container_width=True):
    st.session_state.v122_page = 'Expanded UK automated research'
    st.rerun()
page = st.session_state.v122_page
st.caption(f'Current workspace: {page}')
st.divider()

if page == 'Expanded UK automated research':
    from expanded_campaign_operations import render_workspace as render_expanded_workspace
    render_expanded_workspace(st)

if page == 'Automated UK research (Stage 5P)':
    from stage5p_operations import render_workspace as render_stage5p_workspace
    render_stage5p_workspace(st)

if page == 'Controlled UK research pilot (Stage 4)':
    from stage4_service import render_workspace as render_stage4_workspace
    render_stage4_workspace(st)

if page == 'Integrated intelligence (Phase 5.12)':
    from phase512_integration import render_workspace as render_integrated_workspace
    render_integrated_workspace(st)

if page == 'Commercial intelligence (Phase 5.0)':
    from phase50f_streamlit import render_workspace
    render_workspace(st)

if page == 'Overview':
    from phase3f_dashboard import render_preview
    with st.expander('Phase 3.0F — Marketplace intelligence preview', expanded=False):
        render_preview(st)

    from phase31g_research import render_preview as render_amazon_research
    with st.expander('Phase 3.1G — Amazon commercial intelligence preview', expanded=False):
        render_amazon_research(st)

    from phase32g_dashboard import render_preview as render_historical_assessment
    with st.expander('Phase 3.2G — Historical demand intelligence preview', expanded=False):
        render_historical_assessment(st)

    from phase33g_dashboard import render_preview as render_competition_assessment
    with st.expander('Phase 3.3G — Competition and supplier intelligence preview', expanded=False):
        render_competition_assessment(st)

    from phase34g_dashboard import render_preview as render_profitability_assessment
    with st.expander('Phase 3.4G — Profitability intelligence preview', expanded=False):
        render_profitability_assessment(st)

    from phase40g_dashboard import render_preview as render_discovery_dashboard
    with st.expander('Phase 4.0G — Unified discovery and scheduling preview', expanded=False):
        render_discovery_dashboard(st)

    from phase42_operations import render_preview as render_operations
    with st.expander('Phase 4.2 — Operational reporting preview', expanded=False):
        render_operations(st)

    from phase42_permanent import render as render_permanent
    with st.expander('Phase 4.2 — Stored operational reports', expanded=False):
        render_permanent(st)

    st.subheader('Automated commercial assessment — latest Neon evidence')
    st.caption('Automatically loads stored evidence when Overview opens. No CSV upload, manual price entry, provider call, or database write. This is not a verified Amazon opportunity feed.')
    if database_configured():
        try:
            commercial_report = load_dashboard()
            st.metric('Products assessed from Neon', commercial_report['products_assessed'])
            st.metric('Verified purchasing opportunities', commercial_report['verified_commercial_opportunities'])
            commercial_rows = display_rows(commercial_report)
            if commercial_rows:
                st.dataframe(pd.DataFrame(commercial_rows), use_container_width=True, hide_index=True)
            else:
                st.info('No products are stored in Neon yet.')
            st.warning('All profit figures are operator-entered scenarios. Amazon sales, live fees, supplier costs and 12-month demand remain unverified. No buying recommendation is issued.')
        except Exception:
            st.error('Could not load the Neon commercial assessment. Check database connectivity and Render logs; no data was changed.')
    else:
        st.info('DATABASE_URL is not configured in this deployment.')

    st.subheader('Phase 2V: Protected Render email verification')
    st.caption('Synthetic test only. No automatic email sending. One send attempt per running process.')
    token = st.text_input('Email test operator token', type='password', key='phase2v_operator')
    if authorized(token):
        if st.button('Verify Brevo authentication and sender', key='phase2v_verify'):
            st.session_state['phase2v_preflight'] = verify(token)
        preflight = st.session_state.get('phase2v_preflight')
        if preflight is not None:
            st.json(preflight)
            if ready(preflight):
                confirmed = st.checkbox('I authorize one synthetic test email', key='phase2v_confirm')
                if st.button('Send one controlled test email', disabled=not confirmed, key='phase2v_send'):
                    st.json(send_test(token, confirmed))
                    st.caption('ACCEPTED means provider acceptance only. Check your inbox before confirming delivery.')
    else:
        st.session_state.pop('phase2v_preflight', None)
        st.info('Operator token required. Email actions are disabled.')

    st.subheader('Research overview — repository CSV data')
    st.info('Research-only dashboard. No verified Amazon unit sales, product buy recommendations, or purchasing integration.')
    overview, details = inspect_stored()
    monthly_path = Path('data/monthly.csv')
    product_count = 0
    if monthly_path.exists():
        try:
            monthly = pd.read_csv(monthly_path)
            if {'market','asin'}.issubset(monthly.columns):
                product_count = len(monthly[monthly.market.isin(markets)][['market','asin']].drop_duplicates())
        except Exception:
            st.warning('Monthly data could not be read; use Data readiness for details.')
    a,b,c = st.columns(3)
    a.metric('Products in repository monthly CSV', product_count)
    b.metric('Research budget', f'€{budget:,}')
    c.metric('Verified Amazon sales feed', 'Not connected')
    st.write('**Repository CSV data readiness (not Neon)**')
    st.dataframe(overview, use_container_width=True, hide_index=True)
    st.caption('Zero rows above means the deployment has no repository CSV observations; it does not mean Neon has no records.')
    if database_configured():
        st.write('**Neon search-interest readiness (separate persistent storage)**')
        try:
            interest_info = read_interest_summary()
            st.metric('Neon search-interest observations', interest_info['rows'])
            st.metric('Neon search-interest keywords', interest_info['keywords'])
            if interest_info['rows']:
                st.dataframe(pd.DataFrame(interest_info['series']), hide_index=True, use_container_width=True)
            else:
                st.info('No stored Neon search-interest observations were found.')
        except Exception:
            st.warning('Neon search-interest status could not be read. No database changes were made.')
    st.caption('Use the horizontal navigation to open a research workspace. All profitability and competition results are scenario assessments, not verified investment opportunities.')

def download_template(label,fields,filename,example):
    st.download_button(label,pd.DataFrame([example]).reindex(columns=fields).to_csv(index=False),filename,'text/csv')


if page == '12-month research':
    st.subheader('Historical product research')
    st.write('Upload monthly research observations from a source you are permitted to use. The demand_index must be a consistent, documented 0–100 proxy. It is NOT units sold.')
    example={k:('UK' if k=='market' else 'B000EXAMPLE' if k=='asin' else 'Example product' if k=='product' else '2026-01' if k=='month' else 'Documented source URL and methodology' if k=='source' else False if k=='verified' else 50 if k in ['demand_index','competition_index'] else 0) for k in REQUIRED}
    download_template('Download monthly research CSV template',REQUIRED,'monthly_research_template.csv',example)
    file=st.file_uploader('Monthly research CSV',type=['csv'],key='monthly')
    stored=Path('data/monthly.csv')
    if file or stored.exists():
        try:
            df=pd.read_csv(file) if file else pd.read_csv(stored)
            if not file: st.caption('Using repository-stored research observations; data is not independently verified.')
            result=evaluate(df,budget)
            if not result.empty:
                result=result[result.market.isin(markets)]
                st.metric('Products assessed',len(result))
                st.dataframe(result,use_container_width=True,hide_index=True)
                st.download_button('Export assessments',result.to_csv(index=False),'amazon_v1_1_assessments.csv','text/csv')
                st.caption('TEST PURCHASE CANDIDATE is a heuristic screen, not a verified investment recommendation. Confirm fees, restrictions, VAT, supplier and demand before buying.')
            else:st.info('No usable observations in this upload.')
        except Exception as exc:st.error(f'Could not analyse research: {exc}')
    else:st.info('No research uploaded. No product recommendations available.')
if page == 'Amazon rank snapshots':
    st.subheader('Amazon bestseller-rank observations')
    st.write('Upload manually recorded, dated public category-rank snapshots. Ranks from different categories are not directly comparable. A rank is NOT a sale count. This tab never issues a purchase recommendation.')
    download_template('Download rank snapshot CSV template',RANK_FIELDS,'rank_snapshot_template.csv',{'market':'UK','asin':'B000EXAMPLE','product':'Example product','observed_at':'2026-11-01','best_seller_rank':250,'category':'Home & Kitchen','source_url':'https://www.amazon.co.uk/'})
    file=st.file_uploader('Rank snapshots CSV',type=['csv'],key='rank')
    stored=Path('data/ranks.csv')
    if file or stored.exists():
        try:
            d=import_rank_snapshots(file if file else stored)
            if not file: st.caption('Using repository-stored rank observations.')
            summary=rank_summary(d)
            if not summary.empty:
                st.dataframe(summary[summary.market.isin(markets)],use_container_width=True,hide_index=True)
                st.download_button('Export rank research',summary.to_csv(index=False),'rank_research.csv','text/csv')
            else:st.info('No valid rank observations.')
        except Exception as exc:st.error(f'Invalid rank file: {exc}')
if page == 'External search interest':
    st.subheader('Optional external search-interest research')
    st.write('Upload monthly 0–100 relative interest observations (for example, from an authorised manual Google Trends export). Search interest is not Amazon demand or actual purchases. UK and Ireland must be researched separately.')
    download_template('Download search interest CSV template',TREND_FIELDS,'search_interest_template.csv',{'market':'IE','keyword':'drawer organiser','month':'2026-01','search_interest':50,'source':'Manual Google Trends export, Ireland'})
    file=st.file_uploader('Search-interest CSV',type=['csv'],key='interest')
    stored=Path('data/interest.csv')
    if file or stored.exists():
        try:
            d=import_search_interest(file if file else stored)
            if not file: st.caption('Using repository-stored search-interest observations.')
            summary=search_interest_summary(d)
            if not summary.empty:
                st.dataframe(summary[summary.market.isin(markets)],use_container_width=True,hide_index=True)
                st.download_button('Export search interest',summary.to_csv(index=False),'search_interest_research.csv','text/csv')
                st.caption('This upload is not saved until you explicitly select the Neon save button below.')
                if st.button('Save validated search-interest observations to Neon', key='v2_save_interest'):
                    try:
                        checked = validate_interest(pd.read_csv(io.BytesIO(file.getvalue()))) if file else None
                        if checked is None:
                            st.warning('Upload a CSV before saving. Repository data is not saved automatically.')
                        else:
                            result = save_interest(checked)
                            st.success(f"Neon: {result['inserted']} new rows; {result['existing_not_overwritten']} already present (not overwritten).")
                    except Exception as exc:
                        st.error(f'Neon save failed: {exc}')

            else:st.info('No valid search-interest observations.')
        except Exception as exc:st.error(f'Invalid interest file: {exc}')
if page == 'Stored observations':
    st.subheader('Repository-backed observation history')
    st.write('GitHub Actions can collect authorised CSV feeds weekly and commit validated observations to the repository. Render then reads the committed files after redeployment. No feeds are configured by default.')
    for kind, filename in [('Monthly research','monthly.csv'),('Amazon rank snapshots','ranks.csv'),('External search interest','interest.csv')]:
        path=Path('data')/filename
        if path.exists():
            try:
                d=pd.read_csv(path)
                st.write(f'**{kind}:** {len(d)} stored rows')
                st.download_button(f'Download stored {kind.lower()}',path.read_bytes(),filename,'text/csv',key=filename)
            except Exception as exc: st.error(f'Cannot read {filename}: {exc}')
        else: st.info(f'{kind}: no stored feed yet')
    st.caption('Scheduled runs do not manufacture historical observations. An authorised source must supply each dated record.')
if page == 'Data readiness':
    st.subheader('Data readiness and coverage audit')
    st.write('This page verifies what is actually stored. It does not retrieve Amazon sales or claim a feed is configured.')
    overview,details=inspect_stored()
    try:
        stored_interest = load_interest()
        interest_count = len(stored_interest)
        overview.loc[overview.source.eq('interest'), 'rows'] = interest_count
        overview.loc[overview.source.eq('interest'), 'status'] = ('NEON STORED / SEARCH INTEREST ONLY' if interest_count else 'NOT CONFIGURED / NO DATA')
        if interest_count:
            overview.loc[overview.source.eq('interest'), 'last_observation'] = stored_interest.month.max()
            overview.loc[overview.source.eq('interest'), 'days_since_latest'] = None
    except Exception as exc:
        st.warning(f'Neon search-interest check unavailable: {exc}')
    st.dataframe(overview,use_container_width=True,hide_index=True)
    if 'stored_interest' in locals() and not stored_interest.empty:
        st.caption('These are documented Google search-interest records, not Amazon sales or verified demand.')
        st.dataframe(search_interest_summary(stored_interest),use_container_width=True,hide_index=True)
        st.download_button('Export stored search interest from Neon',stored_interest.to_csv(index=False),'neon_search_interest.csv','text/csv')
    if 'monthly' in details and 'coverage' in details['monthly']:
        st.write('**12-month coverage by product and marketplace**')
        coverage=details['monthly']['coverage']
        st.dataframe(coverage,use_container_width=True,hide_index=True)
        st.download_button('Download coverage audit',coverage.to_csv(index=False),'coverage_audit.csv','text/csv')
        st.caption('Complete 12-month coverage means 12 observed months, not verified sales or reliable forecasts.')
    for kind,info in details.items():
        if 'error' in info: st.error(f'{kind}: {info["error"]}')
    st.info('To populate this audit, upload legitimately obtained observations or configure an authorised CSV feed in GitHub Actions. Without a feed, scheduled jobs collect nothing.')
if page == 'Product catalogue':
    st.subheader('Live product identification (free, optional)')
    st.write('Look up a food product by barcode using the public Open Food Facts catalogue. This supplies real product identity information, **not Amazon UK or Ireland sales, prices, bestseller ranks, or resale eligibility**. No product is recommended for purchase from this lookup.')
    barcode=st.text_input('Product barcode (8–14 digits)',placeholder='e.g. barcode printed on packaging')
    if st.button('Look up product',type='primary'):
        try:
            result=lookup_barcode(barcode)
            if result['found']:
                st.success('Product record found in Open Food Facts')
                st.write('**Name:**',result['name'] or 'Not provided')
                st.write('**Brand:**',result['brand'] or 'Not provided')
                st.write('**Quantity:**',result['quantity'] or 'Not provided')
            else:st.info('No catalogue record found for this barcode.')
            st.link_button('View source record',result['source_url'])
            st.warning('Amazon sales, selling price, fees, product restrictions and 12-month demand are NOT verified by this source.')
        except Exception as exc:st.error(f'Catalogue lookup unavailable: {exc}')
    st.caption('Source: Open Food Facts community-maintained data. Product coverage and correctness vary. Data may be subject to Open Database License obligations; check terms before reuse.')
if page == 'Free data integration':
    st.subheader('Free data integration centre')
    st.caption('V1.19: manual documented records, durable history, provider cooldowns and diagnostics. No sales inference.')
    if 'provider_guard' not in st.session_state:
        st.session_state.provider_guard = ProviderGuard()
    guard = st.session_state.provider_guard
    for provider_name in ['Open Food Facts', 'UPCitemdb']:
        remaining = guard.remaining(provider_name)
        st.caption(f'{provider_name}: ' + (f'cooldown active ({remaining} seconds remaining)' if remaining else 'no local cooldown'))
    if st.button('Run connection diagnostics (both providers)', key='v182_diagnostics'):
        for provider in ['Open Food Facts', 'UPCitemdb']:
            if guard.remaining(provider):
                st.warning(f'{provider}: diagnostics skipped during cooldown; no request sent.')
                continue
            diagnostic = check_provider(provider)
            st.write(diagnostic['provider'], diagnostic)
            if not diagnostic['reachable']:
                if diagnostic.get('http_status') in (403, 429):
                    error = CatalogueConnectionError(provider, diagnostic['http_status'],
                                                     diagnostic['message'], diagnostic.get('retry_after'))
                    guard.record_error(provider, error)
                st.warning('Provider denied or could not complete the request. Browser access does not guarantee server access.')
            else:
                guard._log(provider, 'diagnostic_success', 200)
    if guard.events:
        with st.expander('Recent API request events (this session only)'):
            st.dataframe(pd.DataFrame(guard.events[-30:]), hide_index=True)
    st.info('Live barcode identity lookups are available on demand. Neither provider supplies Amazon prices, sales, rankings or resale eligibility. No paid credentials required.')
    st.write('**Sources:** [UPCitemdb](https://www.upcitemdb.com/api) (general retail catalogue, public trial endpoint) and [Open Food Facts](https://world.openfoodfacts.org/) (primarily foods). Provider rate limits, coverage and terms apply. UPCitemdb free usage can change.')
    source=st.selectbox('Catalogue provider', ['UPCitemdb','Open Food Facts'])
    code=st.text_input('Barcode (8–14 digits)',key='v18_code')
    if 'catalogue_observations' not in st.session_state:
        st.session_state.catalogue_observations=[]
    if st.button('Fetch live product metadata',type='primary'):
        try:
            result, result_origin=guard.fetch(source, validate_barcode(code), lookup_product)
            if result['found']:
                record = observation(result)
                st.session_state.catalogue_observations.append(record)
                if database_configured() and st.session_state.get('v19_auto_save', False):
                    try:
                        count = save_observations([record])
                        st.success(f'Product metadata found ({result_origin}); {count} new record saved to Neon.')
                    except Exception as exc:
                        st.warning(f'Found metadata, but database save failed ({type(exc).__name__}); retained in this session.')
                else:
                    st.success(f'Product metadata found ({result_origin}) and added to this session’s export list.')
            else:
                st.info('No exact matching barcode record was returned.')
            st.session_state.last_catalogue_result=result
        except Exception as exc:
            if isinstance(exc, CatalogueConnectionError):
                st.error(str(exc))
                if exc.retry_after: st.info(f'Provider Retry-After: {exc.retry_after}')
                if exc.status == 403: st.info('The provider denied this request from Render. This may require provider support or an approved alternative source; it is not necessarily a barcode problem.')
            else: st.error(f'Lookup failed: {type(exc).__name__}: {exc}')
    result=st.session_state.get('last_catalogue_result')
    if result:
        st.write('**Last result:**',{'source':result['source'],'barcode':result['barcode'],
                                     'found':result['found'],'name':result.get('name',''),
                                     'brand':result.get('brand','')})
        st.markdown(f"[Open provider record]({result['source_url']})")
    st.divider()
    st.subheader('V1.19: ASIN-first Amazon product research')
    st.caption('Record a product identity from an Amazon listing you have inspected. No automatic Amazon lookup, sales history, pricing or resale eligibility is claimed.')
    with st.form('v110_asin_form'):
        asin_input = st.text_input('Amazon ASIN (10 characters)', value='', placeholder='B008S8RJKK')
        asin_market = st.selectbox('Amazon marketplace', ['UK', 'IE'], format_func=lambda x: 'Amazon UK' if x == 'UK' else 'Amazon Ireland')
        asin_name = st.text_input('Product name from listing')
        asin_barcode = st.text_input('EAN / UPC (optional; 8–14 digits)')
        asin_source = st.text_input('Source URL (optional; defaults to Amazon product link)')
        asin_submit = st.form_submit_button('Save ASIN observation to Neon')
    if asin_submit:
        try:
            record = make_asin_observation(asin_input, asin_market, asin_name, asin_barcode, asin_source)
            if database_configured():
                inserted = save_asin_observations([record])
                st.success(f'ASIN observation saved to Neon ({inserted} new record).')
            else:
                st.error('Neon is not configured; no observation was saved. Set DATABASE_URL in Render.')
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f'ASIN database save failed ({type(exc).__name__}). Check Render logs; never share credentials.')
    st.caption('An ASIN can have different offers and availability in each marketplace. A product-page link does not verify that a listing exists.')
    if database_configured() and st.button('Load saved ASIN observations', key='v110_asin_load'):
        try:
            st.session_state.v110_asin_records = load_asin_observations()
        except Exception as exc:
            st.error(f'ASIN retrieval failed ({type(exc).__name__}).')
    asin_records = st.session_state.get('v110_asin_records', [])
    if asin_records:
        asin_frame = pd.DataFrame(asin_records)
        st.dataframe(asin_frame, use_container_width=True, hide_index=True)
        st.download_button('Download ASIN observations CSV', asin_frame.to_csv(index=False),
                           'asin_observations.csv', 'text/csv', key='v110_asin_export')
        asin_frame['month'] = asin_frame['observed_at_utc'].astype(str).str[:7]
        st.write('**Monthly ASIN identity observation counts (not demand)**')
        st.dataframe(asin_frame.groupby(['asin','marketplace','month']).size().reset_index(name='observations'),
                     use_container_width=True, hide_index=True)
    st.divider()
    st.caption('Legacy barcode/EAN/UPC research remains available below.')
    st.subheader('V1.19: Record a documented product identity')
    st.caption('Enter a product you observed from its packaging or a permitted source. This does not assert Amazon availability, price, demand or resale eligibility.')
    with st.form('v19_manual_form'):
        manual_code = st.text_input('Barcode (8–14 digits)', key='v19_manual_barcode')
        manual_name = st.text_input('Product name', key='v19_manual_name')
        manual_brand = st.text_input('Brand (optional)', key='v19_manual_brand')
        manual_quantity = st.text_input('Pack size (optional)', key='v19_manual_quantity')
        manual_url = st.text_input('Source URL (optional)', key='v19_manual_url')
        manual_submit = st.form_submit_button('Record product identity')
    if manual_submit:
        try:
            record = manual_observation(manual_code, manual_name, manual_brand, manual_quantity, manual_url)
            st.session_state.catalogue_observations.append(record)
            if database_configured():
                try:
                    count = save_observations([record])
                    st.success(f'Recorded in Neon: {count} new identity observation.')
                except Exception as exc:
                    st.warning(f'Added to session, but database save failed ({type(exc).__name__}).')
            else:
                st.warning('Added to session only. Configure DATABASE_URL to persist it.')
        except ValueError as exc:
            st.error(str(exc))
    st.divider()
    st.write('**Exportable dated catalogue observations**')
    if database_configured():
        st.success('Persistent PostgreSQL storage configured (DATABASE_URL).')
        st.checkbox('Automatically save successful live lookups to Neon', value=False, key='v19_auto_save')
        st.write('**Database verification (synthetic record only)**')
        st.caption('Creates one fixed, clearly labelled SYSTEM_TEST_ONLY record in PostgreSQL. It is never Amazon product evidence. Repeating the test checks duplicate protection.')
        if st.button('Run database verification', key='v184_verify'):
            try:
                report = verify_database()
                st.success('Database verified: write, read and duplicate protection succeeded.')
                st.json(report)
            except Exception as exc:
                st.error(f'Database verification failed ({type(exc).__name__}). Check Render logs; do not share DATABASE_URL.')
        if st.button('Save session observations to database', key='v183_save'):
            try:
                inserted = save_observations([r for r in st.session_state.catalogue_observations if not is_test_record(r)])
                st.success(f'{inserted} new observations saved; duplicates ignored.')
            except Exception as exc:
                st.error(f'Database save failed ({type(exc).__name__}). Check Render database configuration and logs.')
        if st.button('Load saved observations from database', key='v183_load'):
            try:
                st.session_state.catalogue_observations = [r for r in load_observations() if not is_test_record(r)]
                st.success(f'Loaded {len(st.session_state.catalogue_observations)} observations (maximum 10,000).')
            except Exception as exc:
                st.error(f'Database read failed ({type(exc).__name__}). Check Render database configuration and logs.')
    else:
        st.warning('Persistent storage is NOT configured. Set DATABASE_URL to a durable PostgreSQL database in Render Environment. Until then, observations remain session-only; export CSV for backup. Render local files are ephemeral.')
    st.subheader('V1.19: Database-backed observation timeline')
    st.caption('Shows the number of dated product identity observations, not Amazon demand or sales. Historical months appear only when real dated records exist.')
    if database_configured() and st.button('Refresh observation timeline from Neon', key='v19_timeline_refresh'):
        try:
            st.session_state.v19_history = [r for r in load_observations() if not is_test_record(r)]
        except Exception as exc:
            st.error(f'History retrieval failed ({type(exc).__name__}).')
    history_records = st.session_state.get('v19_history', [])
    if history_records:
        st.dataframe(pd.DataFrame(timeline(history_records)), use_container_width=True, hide_index=True)
        st.caption(f'{len(history_records)} retrieved identity records; no 12-month Amazon sales history is inferred.')
    else:
        st.info('Refresh after recording a product to see its dated identity history.')
    uploaded=st.file_uploader('Optional: merge a previous catalogue observations CSV',type=['csv'],key='v18_merge')
    try:
        base=pd.read_csv(uploaded) if uploaded is not None else pd.DataFrame(columns=FIELDS)
        if not set(FIELDS).issubset(base.columns):
            raise ValueError('Uploaded file does not match the V1.8 catalogue observation format.')
        merged=base[FIELDS].copy()
        for record in st.session_state.catalogue_observations:
            if not is_test_record(record):
                merged=merge_observations(merged,record)
        st.metric('Exportable catalogue observations',len(merged))
        if uploaded is not None and database_configured() and st.button('Import validated CSV observations to Neon', key='v19_csv_import'):
            try:
                from research_history import validate_import_rows
                imported = validate_import_rows(base.to_dict('records'))
                inserted = save_observations(imported)
                st.success(f'{inserted} new records imported; existing records skipped.')
            except Exception as exc:
                st.error(f'CSV import rejected: {exc}')
        if not merged.empty:
            st.dataframe(merged,use_container_width=True,hide_index=True)
        st.download_button('Download observations CSV',merged.to_csv(index=False),
                           'catalogue_observations.csv','text/csv',key='v18_export')
    except Exception as exc:
        st.error(f'Could not merge observations: {exc}')
    stored_catalogue=Path('data/catalogue_observations.csv')
    if stored_catalogue.exists():
        try:
            saved=pd.read_csv(stored_catalogue)
            st.caption(f'Repository-stored catalogue observations: {len(saved)} rows. Download and merge this file before recording more observations.')
            st.download_button('Download repository catalogue CSV',stored_catalogue.read_bytes(),
                               'catalogue_observations.csv','text/csv',key='v18_stored')
        except Exception as exc:
            st.error(f'Could not read repository catalogue CSV: {exc}')
    st.caption('These records document product identities, not historical Amazon market prices or sales. Keepa adapter is a future integration, not connected in V1.8.')

if page == 'Demand intelligence':
    st.subheader('12-month demand intelligence (observed proxy data)')
    st.write('Measures completeness, variation and possible spikes in a documented 0–100 demand proxy. It cannot establish actual sales, annual seasonality or future demand.')
    history_file = st.file_uploader('Upload monthly research CSV for demand analysis', type=['csv'], key='demand_history')
    history_path = Path('data/monthly.csv')
    if history_file is not None or history_path.exists():
        try:
            observations = pd.read_csv(history_file if history_file is not None else history_path)
            analysed = analyse_history(observations)
            if not analysed.empty:
                analysed = analysed[analysed.market.isin(markets)]
                st.dataframe(analysed, use_container_width=True, hide_index=True)
                st.download_button('Download demand intelligence CSV', analysed.to_csv(index=False), 'v1_5_demand_intelligence.csv', 'text/csv')
                st.warning('All scores are descriptive proxy measures, not verified Amazon demand, unit sales or buying recommendations. One year cannot prove recurring annual seasonality.')
            else: st.info('No valid observations in the current 12-month window.')
        except Exception as exc: st.error(f'Could not analyse demand history: {exc}')
    else: st.info('Upload real observations or configure an authorised feed. No historical observations have been fabricated.')
if page == 'Method & safeguards':
    st.subheader('What V1.8 does and does not do')
    st.markdown('''- **Free research:** accepts user-provided CSV research and optionally queries Open Food Facts for live barcode metadata; no paid API key.\n- **No Amazon scraping:** does not fetch Amazon pages, bypass access controls, or claim unauthorised API access.\n- **No backfilled history:** if you start recording ranks today, it takes 12 months to accumulate 12 months of genuine monthly observations unless you already have lawful historical data.\n- **No actual unit sales:** Amazon bestseller rank and search-interest indices are proxies.\n- **No automatic market mapping:** Amazon UK and Ireland are separate markets.\n- **No live supplier verification:** `verified=true` is an operator assertion; verify independently.\n- **No purchases:** recommendations are research screens only.\n- **Storage:** GitHub-committed CSV files persist across Render restarts; uploaded files remain temporary unless separately committed. Do not commit private data to a public repository.\n- **Costs:** all monetary data in EUR; consider FX, VAT, marketplace fees, returns, import duties and compliance before investing.''')

if page == 'Profitability scenarios':
    st.subheader('V1.8 product profitability scenarios')
    st.warning('Research-only calculator. All fees, VAT treatment and costs are operator-entered assumptions, not live Amazon quotes. Do not treat a passing result as permission or advice to buy.')
    market=st.selectbox('Marketplace scenario', ['Amazon UK', 'Amazon Ireland'])
    st.caption('All figures must be in EUR. For UK GBP figures, convert externally using a documented exchange rate and account for currency conversion charges. Fees and tax treatment differ by seller, product, fulfilment and country.')
    left,right=st.columns(2)
    with left:
        price=st.number_input('Selling price (€)',min_value=0.01,value=24.99,step=0.50)
        cost=st.number_input('Unit purchase cost, VAT-inclusive if claiming input VAT (€)',min_value=0.0,value=9.00,step=0.50)
        referral=st.number_input('Referral fee assumption (%)',min_value=0.0,max_value=100.0,value=15.0,step=0.5)
        fulfil=st.number_input('Fulfilment or delivery fee per unit (€)',min_value=0.0,value=3.50,step=0.25)
        inbound=st.number_input('Inbound shipping per unit (€)',min_value=0.0,value=0.75,step=0.25)
        packaging=st.number_input('Packaging per unit (€)',min_value=0.0,value=0.25,step=0.25)
    with right:
        other=st.number_input('Other unit costs (€)',min_value=0.0,value=0.50,step=0.25)
        returns=st.number_input('Returns/refunds reserve (% of selling price)',min_value=0.0,max_value=100.0,value=3.0,step=0.5)
        vat_rate=st.number_input('Scenario VAT rate (%) — enter applicable rate',min_value=0.0,max_value=100.0,value=0.0,step=0.5)
        vat_included=st.checkbox('Selling price includes VAT that seller must remit',value=False)
        vat_recoverable=st.checkbox('Purchase cost includes recoverable input VAT at scenario rate',value=False)
        referral_gross=st.checkbox('Apply referral rate to VAT-inclusive selling price',value=True)
        min_profit=st.number_input('Minimum net profit per unit (€)',min_value=0.0,value=4.0,step=0.5)
        min_roi=st.number_input('Minimum ROI on purchase cost (%)',min_value=0.0,value=25.0,step=5.0)
    try:
        r=calculate(price=price,unit_cost=cost,referral_pct=referral,fulfilment_fee=fulfil,
                    inbound_shipping=inbound,packaging=packaging,other_cost=other,
                    return_reserve_pct=returns,vat_rate_pct=vat_rate,vat_included=vat_included,
                    vat_recoverable=vat_recoverable,referral_on_gross=referral_gross)
        a,b,c=st.columns(3)
        a.metric('Scenario net profit per unit',f"€{r['net_profit_eur']:.2f}")
        b.metric('Scenario ROI', 'N/A' if r['roi_on_purchase_cost_pct'] is None else f"{r['roi_on_purchase_cost_pct']:.2f}%")
        c.metric('Scenario break-even price','Not attainable' if r['break_even_price_eur'] is None else f"€{r['break_even_price_eur']:.2f}")
        st.write('**Scenario screening:**',screen(r,min_profit,min_roi))
        st.dataframe(pd.DataFrame([{'component':k,'value':v} for k,v in r.items()]),hide_index=True,use_container_width=True)
        export={'marketplace_scenario':market,**r,'threshold_status':screen(r,min_profit,min_roi)}
        st.download_button('Download profitability scenario CSV',pd.DataFrame([export]).to_csv(index=False),'v1_6_profitability_scenario.csv','text/csv')
        st.caption('Not modelled: seller plan subscription, storage, long-term storage, advertising, returns processing, category-specific fee rules, duties, tax obligations, FX spreads, and cash-flow timing unless included in Other costs. VAT calculation is simplified and may not reflect your legal treatment. Verify Amazon fees and tax with official sources before any transaction.')
    except ValueError as exc:
        st.error(str(exc))

if page == 'ASIN price tracking':
    st.subheader('V1.19: ASIN price and cost observation history')
    st.warning('All values are manually entered and in EUR. Profit and ROI are simplified estimates, excluding VAT, taxes, storage, subscriptions and any unentered expenses. No Amazon price feed or sales feed is connected.')
    with st.form('v112_snapshot'):
        a,b=st.columns(2)
        with a:
            price_asin=st.text_input('ASIN',placeholder='B008S8RJKK')
            price_market=st.selectbox('Marketplace', ['UK','IE'],key='v112_market')
            selling=st.number_input('Observed selling price (€)',min_value=0.0,value=20.0,step=0.5)
            supplier=st.number_input('Supplier purchase cost (€)',min_value=0.0,value=8.0,step=0.5)
            referral_fee=st.number_input('Assumed referral fee (%)',min_value=0.0,max_value=100.0,value=15.0,step=0.5)
        with b:
            fulfil_fee=st.number_input('Fulfilment/delivery per unit (€)',min_value=0.0,value=3.0,step=0.25)
            inbound_fee=st.number_input('Inbound shipping per unit (€)',min_value=0.0,value=0.5,step=0.25)
            other_fee=st.number_input('Other costs per unit (€)',min_value=0.0,value=0.5,step=0.25)
            returns_fee=st.number_input('Returns reserve (%)',min_value=0.0,max_value=100.0,value=3.0,step=0.5)
            source_note=st.text_input('Source note (required)',placeholder='Amazon UK page checked manually on date; supplier quote reference')
        submitted=st.form_submit_button('Save price and cost snapshot to Neon')
    if submitted:
        try:
            snap=build_snapshot(price_asin,price_market,selling,supplier,referral_fee,
                fulfil_fee,inbound_fee,other_fee,returns_fee,source_note)
            inserted=save_snapshot(snap)
            st.success(f'{inserted} new price snapshot saved to Neon.' if inserted else 'Duplicate snapshot ignored.')
            st.metric('Estimated net profit per unit',f"€{snap['estimated_profit_eur']:.2f}")
            st.metric('Estimated ROI', 'N/A' if snap['estimated_roi_pct'] is None else f"{snap['estimated_roi_pct']:.2f}%")
        except (ValueError,RuntimeError) as exc: st.error(str(exc))
        except Exception as exc: st.error(f'Database operation failed ({type(exc).__name__}). Check Render logs.')
    st.divider()
    st.write('**Saved ASIN price snapshots**')
    filter_asin=st.text_input('Filter by ASIN (optional)',key='v112_filter')
    if st.button('Load price history from Neon'):
        try:
            history=load_snapshots(asin=filter_asin.strip() or None)
            st.session_state['v112_history']=history
        except ValueError as exc: st.error(str(exc))
        except Exception as exc: st.error(f'Could not retrieve history ({type(exc).__name__}).')
    history=st.session_state.get('v112_history',[])
    if history:
        history_df=pd.DataFrame(history)
        st.dataframe(history_df,use_container_width=True,hide_index=True)
        st.download_button('Download price observations CSV',history_df.to_csv(index=False),
            'asin_price_observations.csv','text/csv')
        history_df['observed_at_utc']=pd.to_datetime(history_df['observed_at_utc'],utc=True)
        history_df['selling_price_eur']=pd.to_numeric(history_df['selling_price_eur'])
        for (asin,market),group in history_df.groupby(['asin','marketplace']):
            if len(group)>1:
                st.write(f'**{asin} ({market}) — observed price timeline**')
                st.line_chart(group.sort_values('observed_at_utc').set_index('observed_at_utc')['selling_price_eur'])
    else:
        st.info('No price snapshots loaded. Save a documented observation or load existing history.')

if page == 'ASIN research comparison':
    st.subheader('V1.19: ASIN research comparison and evidence risks')
    st.warning('Scores measure limited research evidence and estimated economics, NOT purchase suitability or demand. Maximum score 90; no score can establish sales. All prices are operator-entered.')
    st.caption('Scoring: positive estimated profit up to 35; ROI up to 15; observation history up to 15; observed price stability up to 15; manually classified competition up to 10. Missing competition earns zero. Score is not a recommendation.')
    with st.expander('Optional manually assessed competition (one ASIN)', expanded=False):
        c_asin=st.text_input('Competition ASIN',placeholder='B008S8RJKK')
        c_market=st.selectbox('Competition marketplace',['UK','IE'])
        c_level=st.selectbox('Documented competition pressure',['Unknown','Low','Medium','High'])
        st.caption('This classification is session-only, not saved to Neon. Use only if you have documented your research.')
    if st.button('Compare saved ASIN price snapshots'):
        try:
            rows=load_snapshots(limit=10000)
            comp={}
            if c_asin.strip() and c_level!='Unknown':
                from asin_research import validate_asin
                comp[(validate_asin(c_asin),c_market)]=c_level.lower()
            st.session_state['v112_comparison']=compare_snapshots(rows,comp)
        except ValueError as exc: st.error(str(exc))
        except Exception as exc: st.error(f'Could not load price snapshots ({type(exc).__name__}).')
    comparison=st.session_state.get('v112_comparison',[])
    if comparison:
        df=pd.DataFrame(comparison)
        compact_cols=['ASIN','Marketplace','Snapshots','History days','Latest price (€)',
            'Latest profit estimate (€)','Latest ROI estimate (%)','Research completeness score / 90']
        st.dataframe(df[compact_cols],use_container_width=True,hide_index=True,column_config={
            'ASIN':st.column_config.TextColumn(width='medium'),
            'Research completeness score / 90':st.column_config.ProgressColumn(min_value=0,max_value=90)})
        st.caption('Compact table for readability. Full details and warnings remain available below and in the CSV export.')
        selection=st.selectbox('Inspect full comparison for ASIN',
            [f"{r['ASIN']} ({r['Marketplace']})" for r in comparison])
        selected=comparison[[f"{r['ASIN']} ({r['Marketplace']})" for r in comparison].index(selection)]
        st.write('**Evidence status:**',selected['Evidence level'])
        st.write('**Competition:**',selected['Competition (manual)'])
        st.write('**Observed price range:**',f"{selected['Observed price range (%)']}%")
        st.write('**Warnings:**')
        for warning in selected['Warnings'].split('; '):
            st.write('• '+warning)
        st.download_button('Export research comparison CSV',df.to_csv(index=False),'asin_research_comparison_v112.csv','text/csv')
        st.info('A higher score means more favourable operator-entered economics and/or more observations under this simple rubric. It is not a demand estimate, validation of Amazon prices, or permission to buy.')
    else: st.info('Click Compare saved ASIN price snapshots to load data from Neon.')

if page == 'ASIN research comparison':
    st.divider()
    st.subheader('V2.0: Consolidated product assessment (read-only)')
    st.caption('Combine existing ASIN comparisons, product identities and explicitly associated Google Trends keywords. A keyword is not automatically linked to an ASIN. No Amazon sales are verified.')
    if st.button('Load consolidated research from Neon', key='v2_consolidate_load'):
        try:
            snapshot_rows = load_snapshots(limit=10000)
            identity_rows = load_asin_observations(limit=10000)
            interest_rows = load_interest(limit=10000)
            st.session_state['v2_consolidate_inputs'] = (compare_snapshots(snapshot_rows), identity_rows, interest_rows)
        except Exception as exc:
            st.error(f'Could not load consolidated evidence: {exc}')
    if 'v2_consolidate_inputs' in st.session_state:
        comparison_rows, identity_rows, interest_rows = st.session_state['v2_consolidate_inputs']
        if not comparison_rows:
            st.info('No saved ASIN price snapshots available for comparison.')
        else:
            available = sorted({(str(r['market']).upper(), str(r['keyword']).strip()) for r in interest_rows.to_dict('records')})
            associations = {}
            for item in comparison_rows:
                asin_market = (str(item['ASIN']).upper(), str(item['Marketplace']).upper())
                options = ['No keyword linked'] + [keyword for market, keyword in available if market == asin_market[1]]
                chosen = st.selectbox(f"Optional search keyword for {asin_market[0]} ({asin_market[1]})", options,
                                      key=f'v2_keyword_{asin_market[0]}_{asin_market[1]}')
                if chosen != 'No keyword linked':
                    associations[asin_market] = chosen
            report = consolidate(comparison_rows, identity_rows, interest_rows, associations)
            st.dataframe(pd.DataFrame(report), use_container_width=True, hide_index=True)
            st.download_button('Export consolidated product assessment CSV',
                               pd.DataFrame(report).to_csv(index=False),
                               'v2_consolidated_product_assessment.csv', 'text/csv',
                               key='v2_consolidate_export')
            st.warning('These are operator-entered price estimates and Google web-search signals, not verified Amazon prices, unit sales, resale eligibility or purchasing recommendations. No database writes occur.')

if page == 'Evidence quality audit':
    st.subheader('V1.19: ASIN evidence quality and freshness audit')
    st.warning('An evidence audit does not validate Amazon sales, actual demand, seller eligibility or profitability. No live Amazon price or sales feed is connected.')
    st.caption('This audit examines documented snapshot counts, distinct dates, history span, recency and source-note traceability. It does not invent or backfill observations.')
    if st.button('Audit saved ASIN price history'):
        try:
            rows = load_snapshots(limit=10000)
            st.session_state['v113_evidence'] = audit_snapshots(rows)
        except Exception as exc:
            st.error(f'Could not audit saved snapshots ({type(exc).__name__}).')
    evidence = st.session_state.get('v113_evidence', [])
    if evidence:
        audit_df = pd.DataFrame(evidence)
        st.metric('ASIN / marketplace combinations audited', len(audit_df))
        st.dataframe(audit_df[['ASIN','Marketplace','Snapshots','Distinct observation days','History days','Age (days)','Evidence status']],
            use_container_width=True,hide_index=True,column_config={'ASIN':st.column_config.TextColumn(width='medium'),
            'Evidence status':st.column_config.TextColumn(width='large')})
        chosen = st.selectbox('Inspect evidence warnings for ASIN', [f"{r['ASIN']} ({r['Marketplace']})" for r in evidence])
        detail = evidence[[f"{r['ASIN']} ({r['Marketplace']})" for r in evidence].index(chosen)]
        st.write('**Evidence gaps and limitations**')
        for warning in detail['Audit warnings'].split('; '):
            st.write('• ' + warning)
        st.download_button('Export evidence audit CSV',audit_df.to_csv(index=False),
            'asin_evidence_audit_v113.csv','text/csv')
    else:
        st.info('Click Audit saved ASIN price history to inspect existing Neon observations.')

if page == 'Research watchlist':
    st.subheader('V1.19: ASIN research watchlist and review schedule')
    st.info('This is an operator-managed review schedule, not automatic collection. Only documented snapshots already stored in Neon count toward historical coverage. Review dates are not evidence of sales or demand.')
    with st.form('watchlist_form'):
        w_asin=st.text_input('ASIN',placeholder='B008S8RJKK')
        w_market=st.selectbox('Marketplace',['UK','IE'],key='watch_market')
        w_priority=st.selectbox('Research priority',['Normal','High','Low'])
        w_interval=st.number_input('Days between observation reviews',min_value=1,max_value=365,value=7,step=1)
        w_source=st.text_input('Source reference (URL, invoice or documentation; optional)',max_chars=500)
        w_notes=st.text_area('Research notes (optional)',max_chars=1000)
        submitted=st.form_submit_button('Save or update watchlist entry in Neon')
    if submitted:
        try:
            entry=validate_entry(w_asin,w_market,w_priority,int(w_interval),w_source,w_notes)
            upsert_entry(entry)
            st.success('Watchlist entry saved to Neon. Existing ASIN/marketplace entries are updated, not duplicated.')
        except (ValueError,RuntimeError) as exc: st.error(str(exc))
        except Exception as exc: st.error(f'Could not save watchlist entry ({type(exc).__name__}). Check Render logs.')
    if st.button('Refresh watchlist and evidence coverage from Neon'):
        try:
            entries=load_entries()
            snapshots=load_snapshots(limit=10000)
            st.session_state['v114_watchlist']=watchlist_status(entries,snapshots)
            if len(snapshots)==10000:
                st.warning('Snapshot query reached its 10,000-record limit. Coverage may be incomplete.')
        except Exception as exc: st.error(f'Could not load watchlist ({type(exc).__name__}). Check Render logs.')
    watch=st.session_state.get('v114_watchlist',[])
    if watch:
        watch_df=pd.DataFrame(watch)
        a,b,c=st.columns(3)
        a.metric('Tracked ASIN/marketplaces',len(watch))
        b.metric('Due for review',sum(r['Review status']=='Due' for r in watch))
        c.metric('30-day history reached',sum(r['30-day coverage']=='Reached' for r in watch))
        st.dataframe(watch_df[['ASIN','Marketplace','Priority','Observation days','History days','Next review due','Review status','Traceable source']],
            use_container_width=True,hide_index=True)
        selected=st.selectbox('Inspect research progress',[f"{r['ASIN']} ({r['Marketplace']})" for r in watch])
        detail=watch[[f"{r['ASIN']} ({r['Marketplace']})" for r in watch].index(selected)]
        st.write('**Evidence coverage milestones (elapsed history, not continuous sampling):**')
        st.write('30 days:',detail['30-day coverage'],' | 90 days:',detail['90-day coverage'],' | 365 days:',detail['365-day coverage'])
        st.write('**Latest documented observation:**',detail['Latest observation'])
        st.write('**Source reference:**',detail['Source reference'] or 'Not provided')
        st.write('**Notes:**',detail['Notes'] or 'None')
        st.download_button('Export watchlist and review schedule CSV',watch_df.to_csv(index=False),
            'asin_research_watchlist_v114.csv','text/csv')
    else: st.info('Add an ASIN above, then click Refresh watchlist and evidence coverage from Neon.')
    st.caption('Observation sources: manual operator entry; authorized external feed if separately configured; independently verified historical sales data not connected. The watchlist does not schedule background jobs or fetch Amazon prices.')

if page == 'Scheduled review audit':
    st.subheader('V1.19: Scheduled research review (dry run)')
    st.info('Read-only watchlist review. No Amazon API requests, price collection, new observations or purchases. The GitHub Actions scheduler produces a JSON report; it does not change your research data.')
    st.write('GitHub Actions schedule: weekdays at 08:15 UTC. GitHub may delay scheduled jobs. You can also run the workflow manually.')
    if st.button('Preview read-only scheduled review now'):
        try:
            entries = load_entries()
            snapshots = load_snapshots(limit=10000)
            if len(snapshots) >= 10000:
                st.error('Price history reached the 10,000-record cap. Review cannot be considered complete.')
            else:
                report = build_report(entries, snapshots)
                st.session_state['v115_report'] = report
        except Exception as exc:
            st.error(f'Review could not be completed ({type(exc).__name__}). Check Neon connection and logs.')
    report = st.session_state.get('v115_report')
    if report:
        a,b,c = st.columns(3)
        a.metric('Tracked ASINs', report['tracked'])
        b.metric('Due for manual review', report['due_count'])
        c.metric('Missing source references', report['missing_source_count'])
        if report['due']:
            st.dataframe(pd.DataFrame(report['due']), use_container_width=True, hide_index=True)
        else:
            st.info('No watchlist entries currently due for manual review.')
        st.json(report)
        import json
        st.download_button('Download dry-run review JSON', json.dumps(report, indent=2), 'research_review_dry_run_v115.json', 'application/json')
    st.caption('To enable GitHub scheduled reviews, add DATABASE_URL as a GitHub Actions repository secret. Do not paste credentials into code or chat. This secret is separate from the Render environment variable.')

if page == 'Controlled collection preview':
    st.subheader('V1.19: Authorized CSV collection preview')
    st.warning('Preview only. No network calls, Neon writes or purchases. Do not upload data you lack permission to use.')
    st.write('Provide a CSV from an authorized source with timestamped EUR price and cost observations. Every row must have an HTTPS source URL and an authorization reference. These are operator claims, not independent verification.')
    example = {'asin':'B008S8RJKK','marketplace':'UK','observed_at_utc':'2026-11-12T12:00:00+00:00','selling_price_eur':'20','supplier_cost_eur':'10','referral_pct':'15','fulfilment_eur':'2','inbound_eur':'0.5','other_eur':'0.5','returns_pct':'3','source_note':'Example only; replace with documented source','source_url':'https://example.org/documented-source','authorization_reference':'Example permission record; replace'}
    download_template('Download authorized feed CSV template', COLUMNS, 'authorized_price_feed_template_v116.csv', example)
    upload = st.file_uploader('Authorized price feed CSV (max 1 MB, 250 rows)', type=['csv'], key='v116_feed')
    if upload is not None and st.button('Validate feed (dry run only)'):
        try:
            st.session_state['v116_report'] = inspect_csv(upload.getvalue())
        except ValueError as exc:
            st.error(str(exc))
    report = st.session_state.get('v116_report')
    if report:
        a,b,c = st.columns(3)
        a.metric('Accepted for preview',report['accepted'])
        b.metric('Rejected',report['rejected'])
        c.metric('Database writes',report['database_writes'])
        if report['rejected_rows']:
            st.dataframe(pd.DataFrame(report['rejected_rows']),use_container_width=True,hide_index=True)
        st.json(report)
        import json
        st.download_button('Download validation report JSON',json.dumps(report,indent=2), 'collection_preview_v116.json','application/json')
    st.caption('No live provider is connected. Previewed rows are NOT imported into Neon. A future stage requires explicit authorization, quotas, provenance review and controlled ingestion tests.')

if page == 'Controlled Neon ingestion':
    st.subheader('V1.19: Operator-approved CSV ingestion into Neon')
    st.warning('This page writes approved records to Neon. No API requests or purchases. Source permission is operator-attested, not independently verified. Do not use the synthetic template row as real evidence.')
    st.write('First validate your CSV in Controlled collection preview. Then upload the same documented, authorized CSV here. Every row must pass validation; partial feeds are rejected.')
    uploaded = st.file_uploader('Authorized price feed for ingestion (max 1 MB, 250 rows)', type=['csv'], key='v117_ingest_file')
    if uploaded is not None:
        payload = uploaded.getvalue()
        try:
            preview = prepare_feed(payload)
            st.success(f"Validated {preview['count']} rows; no records saved yet.")
            st.code(preview['sha256'], language=None)
            st.caption('SHA-256 fingerprint of the exact CSV being approved.')
            acknowledge = st.checkbox('I confirm these are documented observations from a source I am authorized to use, not synthetic example data.', key='v117_attest')
            confirm = st.text_input('To approve database writes, type: I APPROVE THIS CSV INGESTION', key='v117_confirm')
            if st.button('Approve and save validated observations to Neon', disabled=not acknowledge or confirm != 'I APPROVE THIS CSV INGESTION'):
                try:
                    result = ingest_approved_feed(payload, preview['sha256'], confirm)
                    st.session_state['v117_ingest_result'] = result
                    st.success(f"{result['inserted']} new observations saved; {result['duplicates_skipped']} duplicates skipped.")
                except Exception as exc:
                    st.error(f'Ingestion failed ({type(exc).__name__}). No partial transaction should be committed; inspect Neon and logs before retrying.')
        except ValueError as exc:
            st.error(f'CSV rejected: {exc}')
    result = st.session_state.get('v117_ingest_result')
    if result:
        st.json(result)
        import json
        st.download_button('Download ingestion receipt JSON', json.dumps(result, indent=2), 'v117_ingestion_receipt.json', 'application/json')
    st.caption('Duplicate checks use ASIN, marketplace, timestamp and source note. Existing price records are never overwritten. Imported prices remain operator-supplied, not verified Amazon data.')

if page == 'Authorized provider preview':
    st.subheader('V1.19: Authorized provider collection (dry run)')
    st.warning('Opt-in only. No provider configured by default. This does not save to Neon, verify Amazon sales, or purchase products.')
    st.write('Configure an HTTPS JSON feed you are explicitly authorized to access using Render environment variables AUTHORIZED_FEED_URL, AUTHORIZED_FEED_HOST, AUTHORIZED_FEED_PROVIDER and AUTHORIZED_FEED_PERMISSION_REF. The exact host must match. Never enter passwords or API keys in this page.')
    st.caption('Expected JSON: {"observations": [{...CSV template fields...}]}. Up to 250 observations and 1 MB per request. No redirects.')
    if st.button('Fetch authorized provider once (dry run)', key='v118_fetch'):
        try:
            result=preview_authorized_provider()
            st.session_state['v118_provider_result']=result
        except Exception as exc:
            st.error(f'Provider preview failed: {type(exc).__name__}. Check source configuration and Render logs. No database writes were made.')
    if 'v118_provider_result' in st.session_state:
        result=st.session_state['v118_provider_result']
        st.json(result)
        import json
        st.download_button('Download provider dry-run report', json.dumps(result,indent=2), 'v118_provider_report.json', 'application/json')

if page == 'Open Library book catalogue':
    st.subheader('V1.22: Open Library catalogue connection fix (books only)')
    st.info('Open Library can provide book title and publication metadata by ISBN. This is not Amazon pricing, sales history, demand, or an ASIN match.')
    st.caption('One manual HTTPS request when you click Lookup. No automatic scheduling, no Neon writes, no purchases. Respect provider API usage rules.')
    isbn_input = st.text_input('ISBN-10 or ISBN-13', value='9780140328721', key='v119_isbn')
    if st.button('Look up book metadata (read-only)', key='v119_lookup'):
        try:
            st.session_state['v119_result'] = preview_openlibrary(isbn_input)
        except ValueError as exc:
            st.session_state.pop('v119_result', None)
            st.error(f'Catalogue lookup failed: {str(exc)}. No database writes occurred.')
        except Exception as exc:
            st.session_state.pop('v119_result', None)
            st.error(f'Catalogue lookup failed ({type(exc).__name__}). No database writes occurred. Check Render logs.')
    if 'v119_result' in st.session_state:
        st.json(st.session_state['v119_result'])
        import json
        st.download_button('Download catalogue report JSON', json.dumps(st.session_state['v119_result'], indent=2), 'v119_catalogue_preview.json', 'application/json')

if page == 'General product catalogue':
    st.subheader('V1.22: General product catalogue (read-only)')
    st.info('Lookup packaged foods or cosmetics by GTIN/EAN/UPC through a community catalogue. A barcode match does not establish Amazon listing, sales, price or UK/IE demand.')
    st.caption('Manual lookup only. Provider terms and availability apply. Some providers may return HTTP 403 from Render; do not bypass restrictions. No Neon writes or purchases.')
    catalogue_provider = st.selectbox('Public catalogue provider', list(GENERAL_PROVIDERS), key='v120_provider')
    catalogue_barcode = st.text_input('GTIN / EAN / UPC barcode', value='3017620422003', key='v120_barcode')
    if st.button('Look up product metadata (read-only)', key='v120_lookup'):
        try:
            st.session_state['v120_result'] = preview_general_catalogue(catalogue_provider, catalogue_barcode)
        except ValueError as exc:
            st.session_state.pop('v120_result', None)
            st.error(f'Catalogue lookup failed: {exc}. No database writes occurred.')
        except Exception as exc:
            st.session_state.pop('v120_result', None)
            st.error(f'Catalogue lookup failed ({type(exc).__name__}). No database writes occurred.')
    if 'v120_result' in st.session_state:
        st.json(st.session_state['v120_result'])
        import json
        st.download_button('Download product catalogue report JSON', json.dumps(st.session_state['v120_result'], indent=2), 'v120_general_catalogue.json', 'application/json')

if page == 'UPCitemdb provider preview':
    st.subheader('V1.22: UPCitemdb free-trial provider (read-only)')
    st.info('Single barcode lookup, initiated by you. No Neon writes, purchases, or Amazon demand claims. The free provider may limit requests from shared Render IPs.')
    st.caption('The free API has published daily and burst limits. On HTTP 429 or 403 this session pauses further requests. No automatic retries.')
    upc_code = st.text_input('EAN / UPC / GTIN', value='3017620422003', key='v121_barcode')
    import time
    cooldown_until = st.session_state.get('v121_cooldown_until', 0)
    waiting = time.time() < cooldown_until
    if waiting:
        st.warning('Provider lookup paused for this session. Try later; do not repeatedly retry.')
    if st.button('Fetch UPCitemdb once (read-only)', key='v121_lookup', disabled=waiting):
        try:
            st.session_state['v121_result'] = upc_lookup(upc_code)
            st.success('Provider request completed. Catalogue metadata is not Amazon sales evidence.')
        except UPCProviderFailure as exc:
            st.session_state.pop('v121_result', None)
            if exc.code in ('RATE_LIMITED', 'ACCESS_DENIED'):
                st.session_state['v121_cooldown_until'] = time.time() + 24 * 3600
            st.error(f'{exc.code}: {exc}. No database writes occurred.')
        except ValueError as exc:
            st.session_state.pop('v121_result', None)
            st.error(f'Invalid barcode: {exc}. No request or database write.')
        except Exception as exc:
            st.session_state.pop('v121_result', None)
            st.error(f'Lookup failed ({type(exc).__name__}). No database writes occurred.')
    if 'v121_result' in st.session_state:
        st.json(st.session_state['v121_result'])
        import json
        st.download_button('Download UPCitemdb report JSON', json.dumps(st.session_state['v121_result'], indent=2), 'v121_upcitemdb_report.json', 'application/json')

if page == 'Competition analysis':
    st.subheader('Competition and market saturation research')
    st.warning('Manual, source-documented snapshots only. Seller counts and review counts are imperfect competition proxies; no live Amazon competitor data is connected.')
    st.write('Upload a CSV of competitor observations for the same product, marketplace and observation date. This is a descriptive screening tool, not a market-share or sales estimator.')
    example = {'market':'UK','asin':'B000EXAMPLE','observed_at':'2026-11-01','competing_listings':12,
               'median_competitor_price_eur':24.99,'median_review_count':130,
               'source':'Operator-recorded authorised research','notes':'Illustrative example only'}
    download_template('Download competition CSV template', REQUIRED_COMPETITION, 'competition_template.csv', example)
    uploaded = st.file_uploader('Competition observations CSV', type=['csv'], key='competition_csv')
    if uploaded is not None:
        try:
            observed = pd.read_csv(uploaded)
            result = assess_competition(observed)
            result = result[result.market.isin(markets)]
            if result.empty:
                st.info('No valid observations for the selected marketplaces.')
            else:
                st.dataframe(result, use_container_width=True, hide_index=True)
                st.download_button('Download competition assessments', result.to_csv(index=False), 'v1_7_competition.csv', 'text/csv')
                st.caption('Screens indicate relative competition pressure from user-provided data only. They do not measure actual sales, Buy Box share, seller eligibility or total market size.')
        except (ValueError, KeyError) as exc:
            st.error(f'Invalid competition data: {exc}')
    else:
        st.info('No competition observations uploaded. No competition assessments available.')

if page == 'Commercial provider readiness':
    st.subheader('V1.22: Commercial provider readiness (offline, read-only)')
    st.info('This checks configuration only. No Keepa or DataForSEO requests are sent, and no credentials are displayed.')
    provider = st.selectbox('Commercial research provider', ['Keepa', 'DataForSEO'], key='v122_provider')
    st.json(readiness(provider))
    st.warning('Historical Amazon price/rank data is not connected. Do not interpret configuration readiness as verified demand, product profitability or provider authorization.')

if page == 'Commercial provider readiness':
    st.divider()
    st.subheader('External integration safeguards')
    st.warning('Live Keepa preview retired: all future paid research requires separately approved shared-ledger budget enforcement. No live paid requests are enabled here.')
    st.info('eBay research remains synthetic-only. Account-deletion notification processing and provider approval must be resolved before live eBay collection.')


if page == 'Commercial provider readiness':
    st.divider()
    st.subheader('V1.25: Historical evidence quality (offline, read-only)')
    st.info('Upload documented, authorized observations. This checks 12-month coverage and descriptive price/rank statistics. It does NOT verify provider origin, actual Amazon sales, or sustained demand.')
    st.caption('Keepa raw arrays are NOT automatically converted here. All input values must be documented. UK amounts converted to EUR require an external conversion record.')
    st.code(','.join(HISTORICAL_FIELDS), language='text')
    historical_file = st.file_uploader('Historical observations CSV (up to 5000 rows)', type=['csv'], key='v124_history')
    if historical_file is not None:
        try:
            import csv
            import io
            import json
            raw = historical_file.getvalue()
            if len(raw) > 1_000_000:
                raise ValueError('CSV exceeds 1 MB')
            reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
            if not reader.fieldnames or any(field not in reader.fieldnames for field in HISTORICAL_FIELDS):
                raise ValueError('Missing required columns')
            rows = list(reader)
            result = analyse_historical_evidence(rows)
            st.json(result)
            st.download_button('Download offline evidence report', json.dumps(result, indent=2),
                               'v124_evidence_report.json', 'application/json', key='v124_download')
        except (UnicodeError, ValueError, csv.Error) as exc:
            st.error(f'Historical evidence validation failed: {exc}. No database writes.')

if page == 'Commercial provider readiness':
    st.divider()
    st.subheader('V1.25: Keepa historical JSON normalizer (offline, read-only)')
    st.info('Upload one product JSON object exported from a permitted Keepa response. No API calls or database writes. This is not proof of provider origin or sales.')
    asin_v125 = st.text_input('ASIN for offline normalization', value='B008S8RJKK', key='v125_asin')
    fx_v125 = st.text_input('Optional documented GBP-to-EUR exchange rate (leave blank for GBP only)', value='', key='v125_fx')
    upload_v125 = st.file_uploader('Keepa product JSON (max 2 MB)', type=['json'], key='v125_json')
    if upload_v125 is not None:
        try:
            import json
            raw_v125 = upload_v125.getvalue()
            if len(raw_v125) > 2_000_000:
                raise ValueError('JSON exceeds 2 MB')
            product_v125 = json.loads(raw_v125.decode('utf-8-sig'))
            if isinstance(product_v125, dict) and isinstance(product_v125.get('products'), list):
                if len(product_v125['products']) != 1:
                    raise ValueError('Upload must contain exactly one product')
                product_v125 = product_v125['products'][0]
            normalized_v125 = normalize_keepa(product_v125, asin_v125, fx_gbp_to_eur=(fx_v125.strip() or None))
            st.json({k: v for k, v in normalized_v125.items() if k != 'observations'})
            st.dataframe(normalized_v125['observations'][:100], use_container_width=True)
            st.download_button('Download normalized observations JSON', json.dumps(normalized_v125, indent=2),
                               'v125_normalized_keepa.json', 'application/json', key='v125_download')
        except (ValueError, UnicodeError, TypeError, json.JSONDecodeError) as exc:
            st.error(f'Normalization failed: {exc}. No database writes.')

if page == 'Commercial provider readiness':
    st.divider()
    st.subheader('V1.26: Keepa history → 12-month evidence report (offline)')
    st.info('Supply a permitted Keepa JSON product payload. This reuses the V1.25 normalizer and V1.24 coverage analysis without external requests or Neon writes. It does not verify real sales or provider origin.')
    asin_v126 = st.text_input('ASIN for V1.26 evidence report', value='B008S8RJKK', key='v126_asin')
    fx_v126 = st.text_input('Optional operator GBP-to-EUR rate (not date-specific)', value='', key='v126_fx')
    upload_v126 = st.file_uploader('Keepa JSON for 12-month assessment (max 2 MB)', type=['json'], key='v126_json')
    if upload_v126 is not None:
        try:
            import json
            raw_v126 = upload_v126.getvalue()
            if len(raw_v126) > 2_000_000:
                raise ValueError('JSON exceeds 2 MB')
            product_v126 = json.loads(raw_v126.decode('utf-8-sig'))
            if isinstance(product_v126, dict) and isinstance(product_v126.get('products'), list):
                if len(product_v126['products']) != 1:
                    raise ValueError('Exactly one product is required')
                product_v126 = product_v126['products'][0]
            report_v126 = assess_keepa_payload(product_v126, asin_v126, fx_gbp_to_eur=(fx_v126.strip() or None))
            st.json(report_v126)
            st.download_button('Download V1.26 evidence report', json.dumps(report_v126, indent=2),
                               'v126_keepa_evidence.json', 'application/json', key='v126_download')
        except (ValueError, UnicodeError, TypeError) as exc:
            st.error(f'V1.26 analysis failed: {exc}. No database writes.')

