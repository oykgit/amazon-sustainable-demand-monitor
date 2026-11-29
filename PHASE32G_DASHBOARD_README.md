# Phase 3.2G — Historical dashboard and automated demand assessment

Add phase32g_dashboard.py, tests/test_phase32g_dashboard.py, .github/workflows/phase32g-dashboard.yml and this README one by one in main. Replace app.py last only if it matches the previously supplied Phase 3.1G application (apart from the new insertion). Otherwise merge this insertion in Overview, immediately before the existing Automated commercial assessment subheader:

```python
    from phase32g_dashboard import render_preview as render_historical_assessment
    with st.expander('Phase 3.2G — Historical demand intelligence preview', expanded=False):
        render_historical_assessment(st)
```

Run Phase 3.2G Historical Dashboard and Automated Assessment Tests in Actions. Expect 540 selected tests, no failures or skips. The workflow also runs daily at 07:53 UTC; scheduled execution is subject to GitHub availability and repository settings. Download phase32g-dashboard-evidence (XML and JSON). No secrets or new subscriptions needed. The workflow strips known provider/database credentials; this is not independent proof of network isolation.

After Render deployment open Overview and expand Phase 3.2G. All: 8, Candidate: 1, Provisional: 1, Review: 2, Rejected: 3, Blocked: 1. Market and engine filters combine. Select a scenario to inspect upstream decisions, score components, reasons, observed median rank and price, availability and seasonal pattern. Blocked scenarios have no charts. Check older Phase 3.0F and 3.1G previews too.

The report invokes Phase 3.2F demo, reconstructs the exact fixed fixture inputs for chart detail using the prior modules, and checks price/seasonality status consistency. Fixture reconstruction is duplicated from Phase 3.2F and must be kept synchronized; a shared fixture generator is preferable in a future refactor. Scores are heuristic; no real product identity or demand is verified. Ranking is by decision class first, then score, never by score alone. Dashboard recomputes fixtures independently of scheduled artifacts. No persistence, live data, email, purchasing or new navigation items. The full deployed app and unattended schedule still need verification.

Local run: 538 passed, 2 skipped (both Streamlit AppTests, dependency absent). Python syntax compiled. Source reconstructed from uploaded repository and patches, not live main.
