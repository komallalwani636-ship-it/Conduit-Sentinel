# Free-Tier Deployment Guide & Fallback Demo Mode

Conduit Sentinel runs with **zero paid services and zero required API keys** (demo climatology + deterministic rule-based Ask Sentinel engine).

## Option A — One-Command Local Demo (Fresh Clone)

### Docker Compose (no `.env` required)
```bash
docker compose up --build
```
- Dashboard: `http://localhost:5173/?demo=1`
- API docs: `http://localhost:8000/docs`

### Single Script (no Docker)
- **Windows PowerShell:** `./scripts/start_demo.ps1`
- **macOS / Linux:** `bash scripts/start_demo.sh`

---

## Option B — Free Hosted Live Demo

### 1. Deploy Backend (Render Free Web Service or Fly.io)

**Render:**
1. Create a new **Web Service** connected to your GitHub repo.
2. Runtime: **Docker** (uses the root `Dockerfile`, which includes `config/scenarios.json`).
3. Environment variables:
   - `FRONTEND_ORIGIN=https://<your-frontend>.vercel.app` (required for strict CORS)
   - *(Optional)* `GROQ_API_KEY` or `GEMINI_API_KEY` — leave unset to run the deterministic offline engine.
   - *(Optional)* `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` — leave unset if not sending Telegram alerts.
4. Health check path: `/health`

**Fly.io (alternative):**
```bash
fly launch --dockerfile Dockerfile --no-deploy
fly secrets set FRONTEND_ORIGIN=https://<your-frontend>.vercel.app
fly deploy
```

### 2. Deploy Frontend (Vercel or Netlify)

**Vercel:**
1. Import the repo and set **Root Directory** to `web`.
2. Build command: `npm run build` | Output directory: `dist`.
3. Environment variable:
   - `VITE_API_URL=https://<your-backend-url>`
4. Deploy, then copy the generated `https://*.vercel.app` origin back into the backend's `FRONTEND_ORIGIN`.

**Netlify (alternative):**
1. Base directory: `web` | Build command: `npm run build` | Publish directory: `web/dist`.
2. Environment variable: `VITE_API_URL=https://<your-backend-url>`.

---

## Fallback Demo Mode (`?demo=1`)

If the backend is sleeping (free-tier cold start) or offline:
- Append `?demo=1` to any dashboard URL.
- The frontend sends `X-Demo-Mode: 1`, falls back gracefully to cached state in `localStorage` with a clear `OFFLINE` / `DEMO DATA` status badge, and never pretends simulated or cached values are live station telemetry.
