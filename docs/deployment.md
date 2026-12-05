# Local Development & Deployment Guide (Neon + Render + Vercel)

This project runs exclusively on **Neon Serverless PostgreSQL**, **Render** (FastAPI backend), and **Vercel** (React + Vite frontend) — no Docker required.

---

## Step 1: Set Up Neon PostgreSQL (Database)

1. Go to [https://console.neon.tech](https://console.neon.tech) and sign in (or create a free account).
2. Click **Create a project**:
   - **Project name**: `supplymesh-ai`
   - **PostgreSQL version**: `16` (or latest default)
   - **Region**: Pick the region closest to your Render service (for example, `AWS US East (N. Virginia)` or `AWS Asia Pacific (Singapore)`).
3. Open **SQL Editor** in the Neon sidebar and run:
   ```sql
   CREATE EXTENSION IF NOT EXISTS postgis;
   CREATE EXTENSION IF NOT EXISTS pgcrypto;
   ```
   Verify both extensions are enabled (`SELECT postgis_version();`).
4. Go to **Dashboard -> Connection Details**:
   - Copy the **Pooled** connection string (contains `-pooler` in the hostname and `?sslmode=require`).
     - Replace `postgresql://` with `postgresql+psycopg://` for SQLAlchemy 2 + psycopg3.
     - Save this as `DATABASE_URL`.
   - Toggle **Connection pooling** OFF (or select **Direct connection**) and copy the **Direct** connection string.
     - Replace `postgresql://` with `postgresql+psycopg://`.
     - Save this as `DIRECT_DATABASE_URL` (used for Alembic schema migrations).
5. *(Recommended)* Create a second branch in Neon named `dev` or `test` so integration tests never touch your production/demo branch.

---

## Step 2: Configure Local Environment Files

### Backend (`backend/.env`)
1. Copy `backend/.env.example` to `backend/.env`:
   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```
2. Edit `backend/.env`:
   - Set `DATABASE_URL` to your Neon **pooled** URL (`postgresql+psycopg://...`).
   - Set `DIRECT_DATABASE_URL` to your Neon **direct** URL (`postgresql+psycopg://...`).
   - Generate a 64-character `JWT_SECRET_KEY` (run in PowerShell):
     ```powershell
     backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
     ```
   - Keep `CORS_ORIGINS=http://localhost:5173` for local dev.

### Frontend (`frontend/.env`)
1. Copy `frontend/.env.example` to `frontend/.env`:
   ```powershell
   Copy-Item frontend\.env.example frontend\.env
   ```
2. Keep `VITE_API_BASE_URL=http://localhost:8000/api/v1` for local dev.

---

## Step 3: Run Locally

### Terminal 1 — Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Verify: open `http://localhost:8000/health` and `http://localhost:8000/ready` (or `http://localhost:8000/docs`).

### Terminal 2 — Frontend (React + Vite)
```powershell
cd frontend
npm run dev
```
Verify: open `http://localhost:5173`. The landing page banner should display `API Status: OK (development)`.

---

## Step 4: Deploy Backend to Render (Production / Demo)

1. Push your repository to GitHub (ensure `.env` files are never committed).
2. In [https://dashboard.render.com](https://dashboard.render.com), click **New + -> Web Service** and connect your GitHub repository (or use `render.yaml` Blueprint).
3. Configure:
   - **Root Directory**: `backend`
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
   - **Health Check Path**: `/health`
4. Add **Environment Variables** in Render:
   - `APP_NAME=SupplyMesh AI`
   - `APP_ENV=production`
   - `DATABASE_URL=<Neon pooled postgresql+psycopg://... URL>`
   - `DIRECT_DATABASE_URL=<Neon direct postgresql+psycopg://... URL>`
   - `JWT_SECRET_KEY=<generated 64-char secret>`
   - `JWT_ISSUER=supplymesh-ai`
   - `JWT_AUDIENCE=supplymesh-api`
   - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
   - `MODEL_ARTIFACT_DIR=app/ml/artifacts`
   - *(Optional Free-Tier AI & Live Intel Keys — all core & zero-key APIs work without them)*:
     - `GROQ_API_KEY=<optional Groq free key>` (defaults to `openai/gpt-oss-120b`)
     - `TAVILY_API_KEY=<optional Tavily free key (1,000 credits/mo)>`
     - `ORS_API_KEY=<optional OpenRouteService free key (2,000 routes/day)>`
5. Run Alembic migrations against Neon (starting in Phase 2) using `DIRECT_DATABASE_URL` before serving live traffic.

---

## Step 5: Deploy Frontend to Vercel (Production / Demo)

1. Go to [https://vercel.com/new](https://vercel.com/new) and import your GitHub repository.
2. Configure:
   - **Framework Preset**: `Vite`
   - **Root Directory**: `frontend`
   - **Install Command**: `npm ci`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
3. Add **Environment Variables** in Vercel:
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api/v1`
4. Deploy. `frontend/vercel.json` automatically rewrites all client-side routes (`/app/dashboard`, `/app/orders/:id`, etc.) to `/index.html`.
5. Copy your final `https://<your-vercel-app>.vercel.app` domain back into Render's `CORS_ORIGINS` setting and redeploy Render if needed.
