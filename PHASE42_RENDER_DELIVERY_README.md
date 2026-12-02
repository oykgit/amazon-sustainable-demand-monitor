# Phase 4.2 — Secure Render email delivery integration

Synthetic-only. No marketplace collection or purchases. Existing uncertain/claimed reports are never automatically reset. This patch does not change the dashboard or existing database schema. It replaces the daily workflow so GitHub never receives a Brevo key or sends directly in that workflow, regardless of the previous email variable. Other legacy workflows are unchanged.

## Install and test first

1. Set GitHub repository variables `PHASE42_EMAIL_ENABLED=false` and `PHASE42_RENDER_DELIVERY_ENABLED=false` before installing. Leave storage enabled and migration disabled. Add the new Python modules, test, readme and two workflows; replace `.github/workflows/phase42-permanent-run.yml`. Run **Phase 4.2 Render Email Delivery Tests**. This focused suite is offline, not the full project regression.
2. Do not start the preflight or delivery until the new service is configured.

## Provision a separate worker (after tests)

Create a separate Python Web Service in Render, same region as the existing dashboard if available. Select this repository and main branch. Build command: `pip install -r requirements.txt`. Start command: `python phase42_render_delivery.py`. Health check path `/health`. Choose free if available; check workspace limits before creating. Do not edit the existing dashboard service or use the eBay webhook service. Confirm the new service's actual outbound ranges; shared ranges may change and are not unique to the service. Only authorize needed ranges in Brevo. Keep IP blocking enabled. Free services can sleep; wake-up latency and execution limits require real testing. The endpoint is not a general-purpose mail relay.

Create a strong random token locally (e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`), store it in a password manager and configure it only in Render and GitHub Secrets. Never put it in code, URLs, variables, or chat. Render worker environment:

- `PHASE42_RENDER_TOKEN`: random token above
- `PHASE42_RENDER_DELIVERY_ENABLED=true` (allows authenticated preflight)
- `PHASE42_EMAIL_ENABLED=false` (do not send yet)
- `BREVO_API_KEY`: valid Brevo API key, secret; use the existing key or dedicated worker key without revoking other services' keys
- `BREVO_SENDER_EMAIL=smartproductmonitor@gmail.com`
- `REPORT_RECIPIENT_EMAIL=smartproductmonitor@gmail.com`
- `DATABASE_INGESTION_URL`: direct Neon connection string for **monitor_delivery** only, without URI query parameters. This is a separate least-privilege role; the name of the environment variable reuses the existing TLS adapter. Never copy admin or general ingestion credentials to the worker.

Create `monitor_delivery` using Neon SQL Editor as the owner (use Neon role setup to generate a strong password; ensure no elevated roles or memberships, including Neon-created default roles). Prefer `CREATE ROLE monitor_delivery LOGIN NOINHERIT NOCREATEDB NOCREATEROLE NOSUPERUSER` and set a strong password securely; do not put a real password in a repository or chat. Then grant only:

```sql
GRANT CONNECT ON DATABASE neondb TO monitor_delivery;
GRANT USAGE ON SCHEMA phase42_operational TO monitor_delivery;
GRANT SELECT ON phase42_operational.outbox TO monitor_delivery;
GRANT UPDATE (state, token, message_id) ON phase42_operational.outbox TO monitor_delivery;
```

Check actual grants including PUBLIC and role memberships, verify no other commercial table access or schema creation, and confirm the role can connect. No migration needed. Do not grant INSERT, DELETE, TRUNCATE, or administrator access to this role. The worker refuses a connection URI with another username before real delivery. Existing advisory transaction lock and claim/finalization remain unchanged.

GitHub repository secret `PHASE42_RENDER_TOKEN` must match Render; variable `PHASE42_RENDER_URL` is the worker's HTTPS onrender.com origin without trailing slash. Leave GitHub `PHASE42_RENDER_DELIVERY_ENABLED=false` for preflight. Run **Phase 4.2 Render Email Read-only Preflight**. Expected HTTP 200 / PREFLIGHT_PASS, account and senders PASS, sender ACTIVE, email_sent false. No database or email operation in preflight. It tests the worker's outbound IP compatibility; not a delivery test.

## Controlled sending (only after preflight and role verification)

Review Neon outbox and Brevo logs first. Do not automatically reset UNCONFIRMED or CLAIMED records. Existing daily/system rows from Dec 1 remain untouched if uncertain. Use a fresh pending synthetic daily report for the first send. Enable `PHASE42_EMAIL_ENABLED=true` on Render only, and `PHASE42_RENDER_DELIVERY_ENABLED=true` in GitHub once ready for scheduled sends. Keep GitHub `PHASE42_EMAIL_ENABLED=false`. Manually run Phase 4.2 Permanent Synthetic Operations and check Trigger Render delivery output, Neon outbox, Brevo logs and inbox. ACCEPTED means Brevo acceptance, not delivery. Repeat to verify no duplicates, then observe an actual scheduled execution. Disable Render sending or GitHub trigger if verification fails.

Worker limits: three pending messages per call, stops on uncertainty, preflight before each batch, process-level nonblocking lock and existing PostgreSQL advisory lock for claims. A failure after a claim can leave CLAIMED or UNCONFIRMED; reconcile externally before any manual retry. No automatic replay. A shared regional IP allowlist is weaker than a dedicated IP; API key authentication still required. HTTPS terminates at Render. Keep secrets secure. No paid market data required. No real network or Neon writes were performed by local tests. No guarantee of free hosting capacity, IP stability or inbox delivery until verified.
