"""Native Streamlit presentation of synthetic Phase 5.0 evidence only."""
import os
import secrets
import json
from html import escape
from decimal import Decimal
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
    st.markdown("""<div style="background:#163d65;color:#fff;padding:22px;border-radius:12px;border-left:7px solid #d5a44b"><h2 style="color:#fff;margin:0">Commercial Intelligence Centre</h2><p style="color:#e0eaf4;margin:8px 0 0">Phase 5.0 · Amazon UK · Research workspace</p></div>""", unsafe_allow_html=True)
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
    st.markdown("""<style>
    [data-testid="stMetric"] {background:#163d65;border-radius:10px;padding:14px;color:#fff;min-height:110px;border-bottom:4px solid #d5a44b}
    [data-testid="stMetric"] label, [data-testid="stMetric"] [data-testid="stMetricValue"] {color:#fff!important}
    </style>""", unsafe_allow_html=True)
    cols = st.columns(4)
    for col, label, value in zip(cols, ['Unique products (simulated)', 'Historical screen passed', 'Financial screen passed', 'Verified live opportunities'], [report['counts']['discovered_unique'], report['counts']['history_passed'], report['counts']['finance_passed'], 0]):
        col.metric(label, value)
    st.subheader('Product screening results')
    for row in report['pipeline_rows']:
        status = row['discovery']
        color = '#9b2839' if status == 'EXCLUDED_INGESTIBLE' else '#946000' if status == 'PENDING_CLASSIFICATION' or row['history'] == 'PENDING_EVIDENCE' else '#165a50'
        title = escape(str(row['title']))
        fields = ' · '.join(escape(str(row[k]).replace('_',' ').title()) for k in ('discovery','history','finance','sourcing'))
        st.markdown(f'<div style="border:1px solid #cbd5e1;border-left:6px solid {color};border-radius:8px;padding:12px;margin:6px 0"><strong>{title}</strong><br><span style="font-size:.87rem">{fields}</span></div>',unsafe_allow_html=True)
    with st.expander('Full screening table'):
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
            m = q['financial'].get('metrics') or {}
            st.warning('Quotation validity: ' + q['current_date_validity'] + ' — valid until ' + q['valid_until'])
            st.write('Strategy: ' + q['strategy'].replace('_',' ').title() + ' | Quote: ' + qid)
            cols = st.columns(3)
            for col, label, key, prefix in zip(cols, ['Unit profit','Procurement provision','Return on investment'], ['unit_profit_eur','cash_envelope_eur','roi'], ['€','€','']):
                value = m.get(key)
                shown = 'Unavailable' if value is None else (f'{Decimal(str(value))*100:.2f}%' if key == 'roi' else f'{prefix}{Decimal(str(value)):,.2f}')
                col.metric(label, shown)
            st.write(f'Protected reserve: €{capital//5:,}')
            with st.expander('Detailed capital and financial evidence'):
                st.json({'capital_eur':capital,'protected_reserve_eur':capital//5,'strategy':q['strategy'],'quote_id':qid,'valid_until':q['valid_until'],'validity':q['current_date_validity'],'financial':q['financial']})
    st.subheader('Reporting previews — Phase 5.0 cohort')
    st.caption('No notifications stored or sent by this workspace. Production ledger not connected.')
    for n in report['notification_previews']:
        with st.expander(n['subject']): st.json(n['payload'])
    st.subheader('Operational health')
    for label in ('Actual sales and profit','Inventory','Live data providers','Permanent scheduler','Production notification ledger'):
        st.warning(label + ' — not available or not verified')
    st.info('Purchasing disabled · Production readiness not established')
    with st.expander('Outstanding commissioning gates'):
        for gate in report['remaining_gates']:
            st.write(str(gate).replace('_',' ').capitalize())
    st.download_button('Download simulated evidence JSON',json.dumps(report,indent=2,allow_nan=False), 'phase50f-streamlit-evidence.json','application/json',key='phase50f_native_export')
