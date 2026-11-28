"""Read-only presentation of synthetic Phase 3C–E contracts. No live connector."""
import json
import sqlite3
from contextlib import closing
from phase3d_matching import demo
from phase3e_storage import FixtureStore, canonical_evidence


def build_preview():
    candidate = demo()
    review = dict(candidate, match_status='REVIEW_REQUIRED', missing_evidence=['GTIN_UNKNOWN'])
    reject = dict(candidate, match_status='REJECT_CONFLICT', conflicts=['PACK_CONFLICT'])
    rows = []
    with closing(sqlite3.connect(':memory:')) as conn:
        store = FixtureStore(conn)
        for i, report in enumerate((candidate, review, reject), 1):
            fixture = f'fixture-{i}'
            store.save(report, fixture_id=fixture, observed_at='2026-01-01T00:00:00Z')
            for record in store.history(fixture):
                evidence = json.loads(canonical_evidence(record['evidence']))
                rows.append({'Fixture': fixture, 'Observed (synthetic UTC)': record['observed_at'],
                             'Decision': evidence['match_status'], 'Source market': evidence['source_market'],
                             'Target market': evidence['target_market'], 'Currency': evidence['source_currency'],
                             'Asking + shipping (scenario)': evidence['asking_price_plus_shipping'],
                             'EUR subtotal (illustrative)': evidence['illustrative_subtotal_eur'],
                             'Conflicts': ', '.join(evidence['conflicts']) or 'None',
                             'Missing attributes': ', '.join(evidence['missing_evidence']) or 'None',
                             'Verified identity': False, 'Verified demand': False})
    counts = {status: sum(r['Decision'] == status for r in rows) for status in
              ('STRUCTURED_MATCH_CANDIDATE','REVIEW_REQUIRED','REJECT_CONFLICT')}
    return {'phase':'3.0F','mode':'SYNTHETIC_OFFLINE_ONLY','rows':rows,'counts':counts,
            'verified_opportunities':0,'production_database_writes':0,'browse_requests':0,
            'purchase_recommendation':False,'browse_collection_authorized':False,
            'post_activation_authorized':False}


def render_preview(st):
    st.subheader('Phase 3.0F — Marketplace intelligence preview')
    st.warning('SYNTHETIC TEST DATA ONLY. These are not live listings, verified prices or purchasing opportunities.')
    try:
        report = build_preview()
    except Exception:
        st.error('Synthetic preview unavailable. No provider request or production write was attempted.')
        return
    a,b,c,d = st.columns(4)
    a.metric('Fixture records',len(report['rows']))
    b.metric('Structured candidates',report['counts']['STRUCTURED_MATCH_CANDIDATE'])
    c.metric('Needs review',report['counts']['REVIEW_REQUIRED'])
    d.metric('Rejected',report['counts']['REJECT_CONFLICT'])
    selected = st.selectbox('Fixture decision filter', ['All','STRUCTURED_MATCH_CANDIDATE','REVIEW_REQUIRED','REJECT_CONFLICT'], key='phase3f_fixture_filter')
    st.dataframe([r for r in report['rows'] if selected == 'All' or r['Decision'] == selected], hide_index=True, use_container_width=True)
    st.caption('All timestamps, amounts and match scenarios are synthetic. Subtotals exclude taxes, customs and Amazon fees. FX, identity, demand and landed cost are unverified.')
    st.metric('Verified purchase opportunities in preview',0)
    st.info('Reselling: offline matching and temporary storage preview. FBA launch: not implemented. Live provider and scheduler status are not measured by this preview.')
    st.caption('Preview makes no live Browse requests or production database writes. Production collection and deletion activation are not authorized by this module.')

if __name__ == '__main__':
    print(json.dumps(build_preview(), indent=2))
