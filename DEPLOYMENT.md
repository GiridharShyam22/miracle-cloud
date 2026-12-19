# NimbusIQ — Deployment Guide (Free-First)

## Local Development

```bash
# Terminal 1 — Backend
cd backend
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload

# Terminal 2 — Frontend (proxies /api and /health to :8000)
cd frontend
npm run dev
```

## Production Build & Checks

```bash
# Backend verification (uses disposable PostgreSQL 18 cluster)
backend/.venv/bin/pytest backend/tests -v

# Frontend type-check & production bundle
npm --prefix frontend run build
```

## Pre-Production Checklist (Mandatory)
- Re-enable one-time email verification in `backend/app/services/auth_service.py` (currently bypassed for local dev with `TODO(security)`).
- Rotate `GROQ_API_KEY` and set `NIMBUSIQ_ENCRYPTION_KEY`, `COOKIE_SECURE=true`, and `ENVIRONMENT=production` strictly via secret manager/env vars.
- Run database migrations with a separate owner role; run FastAPI strictly with the non-superuser `nimbusiq_app` role.
