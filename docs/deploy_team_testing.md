# Team Testing Deployment (Render or Railway)

This guide puts the Irri Platform online so colleagues can test via a shared URL.

## Option A (recommended): Render Blueprint

### 1) Push repository to GitHub
Ensure `irri_platform/` is committed (including `Dockerfile`, `render.yaml`, and `scripts/start_prod.sh`).

### 2) Create Blueprint in Render
- Render → **New** → **Blueprint**
- Select repository
- Render reads `render.yaml` and creates:
  - `irri-platform-api` (web service)
  - `irri-platform-db` (Postgres)

### 3) Set required environment variables
In the web service settings:
- `SENTINELHUB_CLIENT_ID`
- `SENTINELHUB_CLIENT_SECRET`

Recommended defaults for team demos:
- `ETA_ENGINE_VERSION=hybrid_v2`
- `ENABLE_LANDSAT=false` (avoids Landsat collection warning noise on accounts without access)
- `AUTH_ENABLED=false` (or true if you want role-scoped testing)

### 4) Verify health and dashboard
- Health: `https://<your-service>/v1/health`
- Dashboard: `https://<your-service>/v1/ops/dashboard`
- Job monitor: `https://<your-service>/v1/ops/job-monitor`

### 5) Seed test field data
Use existing job endpoints:
- `POST /v1/jobs/ingest-satellite/{field_id}`
- `POST /v1/jobs/recompute-field/{field_id}`

Then validate outputs:
- `GET /v1/dashboard/fields/{field_id}/overview`
- `GET /v1/fields/{field_id}/timeseries`
- `GET /v1/fields/{field_id}/recommendation/latest`

---

## Option B: Railway (equivalent quick path)

1. Create new project from GitHub repo.
2. Add Postgres plugin.
3. Add service from repo using Dockerfile.
4. Set env vars (same as above), especially `DATABASE_URL`, SentinelHub creds.
5. Expose public domain and validate `/v1/health`.

---

## Production-ish hardening for demos

- Keep `LOG_LEVEL=INFO`
- Keep `OBSERVABILITY_ENABLED=true`
- Restrict CORS/origins if exposing publicly
- Use non-default DB credentials (platform-managed URL already does this)
- Consider enabling auth before sharing outside your team

---

## Rollback

If hybrid behavior needs rollback:
- Set `ETA_ENGINE_VERSION=v1`
- Redeploy service

No schema rollback required for this toggle.
