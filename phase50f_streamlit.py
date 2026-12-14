"""Native Streamlit presentation of synthetic Phase 5.0 evidence only."""
import os
import secrets
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
ENABLE = 'PHASE50F_DASHBOARD_ENABLED'
TOKEN = 'PHASE50F_DASHBOARD_TOKEN'
PAGE = 'Commercial intelligence (Phase 5.0)'


def configured(env):
    token = env.get(TOKEN, '')
    return env.get(ENABLE) == 'true' and isinstance(token, str) and len(token) >= 32


def allowed(candidate, env):
    return (configured(env) and isinstance(candidate, str) and len(candidate) <= 1024
            and secrets.compare_digest(candidate.encode('utf-8'), env[TOKEN].encode('utf-8')))


def load_model(root=ROOT, today=None):
    # No pipeline.run(), Ledger, mock_send, provider calls or production storage.
    from phase50f_dashboard import build
    from phase50h_pipeline import previews
    report = build(root, today or datetime.now(timezone.utc).date())
    rows, notifications = previews(report)  # pure validation + notification previews
    return {**{k:v for k,v in report.items() if k != 'legacy_demo'},
            'pipeline_rows': rows, 'notification_previews': notifications,
            'notification_ledger_status': 'NOT_CONNECTED', 'actionable_opportunities': 0}


def render_workspace(st, env=None, loader=None):
    env = os.environ if env is None else env
    loader = load_model if loader is None else loader
    st.subheader('Phase 5.0 — Commercial intelligence')
    st.caption('Amazon UK · Read-only synthetic evidence · No purchases or emails')
    if not configured(env):
        st.info('Commercial workspace is disabled or not configured.')
        return
    candidate = st.text_input('Commercial dashboard access token', type='password', key='phase50f_native_token', max_chars=1024)
    if not allowed(candidate, env):
        st.info('Authorized access required.')
        return
    try:
        report = loader()
    except Exception:
        st.error('Commercial evidence unavailable. Check deployment logs and fixture availability. No actions taken.')
        return
    st.warning('SIMULATED ONLY. No genuine purchasing opportunities. Expired quotations are not actionable.')
    st.caption(f"Fixture assessment: {report['assessment_date']} | Display date (UTC): {report['display_date']}")
    cols = st.columns(4)
    for col, label, value in zip(cols, ['Unique products (simulated)', 'Historical screen passed', 'Financial screen passed', 'Verified live opportunities'], [report['counts']['discovered_unique'], report['counts']['history_passed'], report['counts']['finance_passed'], 0]):
        col.metric(label, value)
    st.dataframe(report['pipeline_rows'], hide_index=True, use_container_width=True)
    st.subheader('Product evidence and sourcing')
    for p in report['products']:
        with st.expander(p['title'] + ' — ' + p['asin']):
            for name in ('discovery','history','finance','sourcing'):
                st.write(name.title() + ' — simulated')
                st.json(p[name])
    st.subheader('Capital scenarios (historical simulation)')
    capital = st.selectbox('Starting capital (€)', [500,1000], key='phase50f_native_capital')
    for p in report['products']:
        src = p['sourcing']; qid = src['preferences'].get(str(capital))
        if qid is not None:
            q = next(q for q in src['quotes'] if q['quote_id'] == qid)
            st.write(p['title'] + ' — simulated historical preference, NOT actionable')
            st.json({'capital_eur':capital,'protected_reserve_eur':capital//5,'strategy':q['strategy'],'quote_id':qid,'valid_until':q['valid_until'],'validity':q['current_date_validity'],'financial':q['financial']})
    st.subheader('Reporting previews — Phase 5.0 cohort')
    st.caption('No notifications stored or sent by this workspace. Production ledger not connected.')
    for n in report['notification_previews']:
        with st.expander(n['subject']): st.json(n['payload'])
    st.subheader('Operational health')
    st.json({'actual_sales':None,'actual_profit_eur':None,'inventory':None,'live_data_status':'UNAVAILABLE','scheduler_status':'NOT_VERIFIED','notification_ledger_status':'NOT_CONNECTED','production_ready':False,'purchases_enabled':False})
    st.write('Outstanding commissioning gates')
    st.json(report['remaining_gates'])
    st.download_button('Download simulated evidence JSON',json.dumps(report,indent=2,allow_nan=False), 'phase50f-streamlit-evidence.json','application/json',key='phase50f_native_export')
