# NimbusIQ — Deployment Guide (Free-First)

## 1. Database Setup (PostgreSQL 18)

Create the database and the non-superuser runtime role (`nimbusiq_app`) before running migrations:

```sql
CREATE DATABASE nimbusiq;
CREATE ROLE nimbusiq_app WITH LOGIN PASSWORD '<STRONG_APP_PASSWORD>'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT;
```

Run Alembic migrations using your **owner/migration** URL (not `nimbusiq_app`):

```bash
cd backend
DATABASE_MIGRATION_URL="postgresql+asyncpg://<OWNER_USER>:<OWNER_PASSWORD>@<HOST>:5432/nimbusiq" \
  .venv/bin/alembic upgrade head
```

---

## 2. Backend Environment Variables

Set these in your hosting provider's environment settings (or `backend/.env` locally — never commit `.env`):

| Variable | Value / Notes |
|---|---|
| `ENVIRONMENT` | `development` *(keep `development` until email verification & security release checks are re-enabled)* |
| `DATABASE_APP_URL` | `postgresql+asyncpg://nimbusiq_app:<STRONG_APP_PASSWORD>@<HOST>:5432/nimbusiq` |
| `NIMBUSIQ_ENCRYPTION_KEY` | Generate with: `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `CORS_ORIGINS` | Your frontend origin, e.g. `https://your-app.vercel.app` (or `http://localhost:5173`) |
| `COOKIE_SECURE` | `true` for HTTPS deployments (`false` for `http://localhost`) |
| `COOKIE_SAMESITE` | `lax` |
| `PRIVATE_STORAGE_DIR` | `./private_storage` (or `/srv/nimbus/private_storage` in Docker) |
| `GROQ_API_KEY` | Your Groq API key (server-side only) |
| `GROQ_MODEL` | `openai/gpt-oss-120b` |
| `GROQ_FALLBACK_MODEL` | `openai/gpt-oss-20b` |
| `GROQ_ENABLE_AGENTS` | `true` (set `false` to force deterministic fallback) |
| `GROQ_ENABLE_HELP` | `true` |

---

## 3. Backend Deployment (Render / Docker)

- **Render (`render.yaml`):**
  - Root Directory: `backend`
  - Build Command: `pip install -r requirements.lock`
  - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --no-access-log --no-proxy-headers`
  - Health Check: `/health`
- **Docker Compose (`docker-compose.yml`):**
  - `docker compose up --build` (runs PostgreSQL 18 + FastAPI backend on `:8000`)

---

## 4. Frontend Deployment (Vercel)

- Root Directory: `frontend`
- Build Command: `npm run build`
- Output Directory: `dist`
- **Important (`frontend/vercel.json`):** Because `frontend/src/services/api.ts` uses `credentials: "same-origin"` and relative `/api/...` paths, add a rewrite in `frontend/vercel.json` before `"/((?!api/|assets/).*)"` to proxy `/api/:path*` to your deployed backend URL:

```json
{ "source": "/api/:path*", "destination": "https://<YOUR-BACKEND-HOST>/api/:path*" }
```

*(Note: Keep `frontend/vercel.json` CSP/headers intact; if proxying `/api/:path*` through Vercel, cookies remain same-origin.)*

---

## 5. Verification Commands

```bash
# Backend suite (uses disposable PostgreSQL 18 cluster)
backend/.venv/bin/pytest backend/tests -v

# Frontend type-check & production bundle
npm --prefix frontend run build
```
