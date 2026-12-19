# NimbusIQ — Deployment Guide (Render + Vercel, Free-First)

## Zero-Manual-SQL Deployment (Recommended)

NimbusIQ includes an idempotent startup script ([backend/scripts/render_bootstrap.py](backend/scripts/render_bootstrap.py)) and Render Blueprint ([render.yaml](render.yaml)) that automatically:
1. Creates the non-superuser `nimbusiq_app` PostgreSQL role (`NOBYPASSRLS`).
2. Runs all Alembic migrations (`alembic upgrade head`) with RLS + composite FKs.
3. Derives `DATABASE_APP_URL` for the runtime server automatically from Render's `DATABASE_URL` + `NIMBUSIQ_APP_DB_PASSWORD`.

---

## Step 1 — Deploy Backend + PostgreSQL on Render

1. Generate a Fernet encryption key on your Mac:
   ```bash
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. In **Render Dashboard**, click **New + → Blueprint** and select `GiridharShyam22/miracle-cloud`.
3. Render reads `render.yaml` and prompts you for only **3 values**:
   - `NIMBUSIQ_ENCRYPTION_KEY`: paste the Fernet key from step 1
   - `CORS_ORIGINS`: temporary placeholder `http://localhost:5173` (update to your Vercel URL in Step 3)
   - `GROQ_API_KEY`: your Groq API key
4. Click **Apply**. Render provisions `nimbusiq-db` + `nimbusiq-api`, creates `nimbusiq_app`, runs migrations, and gives you your backend URL (e.g. `https://nimbusiq-api.onrender.com`).

---

## Step 2 — Deploy Frontend on Vercel

1. In [frontend/vercel.json](frontend/vercel.json), add this rewrite **before** the SPA catch-all so `/api/*` proxies to Render and cookies stay first-party same-origin:
   ```json
   { "source": "/api/:path*", "destination": "https://<YOUR-RENDER-URL>.onrender.com/api/:path*" },
   ```
2. Commit and push to `main`.
3. In **Vercel Dashboard**, click **Add New → Project** → import `GiridharShyam22/miracle-cloud`:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. Click **Deploy** and copy your Vercel URL (e.g. `https://miracle-cloud.vercel.app`).

---

## Step 3 — Link CORS Origin

In **Render Dashboard → `nimbusiq-api` → Environment**, update:
- `CORS_ORIGINS` = `https://miracle-cloud.vercel.app` (your exact Vercel URL, no trailing slash).

Render redeploys automatically (~30s). Your live app is ready!
