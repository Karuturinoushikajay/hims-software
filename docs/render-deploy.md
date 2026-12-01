# Deploy HIMS demo on Render (no local Docker)

Your PC does **not** need Docker Desktop. Render builds the `Dockerfile` in the cloud.

## One-time setup

1. Push this repo to GitHub (already on `main` if you pushed recently).
2. Open [https://dashboard.render.com](https://dashboard.render.com) → **New** → **Blueprint**.
3. Connect `Karuturinoushikajay/hims-software` (or your fork).
4. Apply `render.yaml` (creates free Postgres + web service `hims-demo`).
5. Wait for the first deploy (5–10 minutes). Free tier spins down after idle; first load can be slow.

## After deploy

- URL: `https://hims-demo.onrender.com` (exact name may vary — check the service page).
- Login banner shows demo users. Default password: `ChangeMeDemo!2026` (from `DEMO_SEED_PASSWORD`).
- Try `receptionist` → Register / Queue / Billing, or `doctor` → EMR / OT / AI.

## Env vars (already in blueprint)

| Key | Purpose |
|---|---|
| `DEMO_MODE=true` | Amber demo banners + public `/api/v1/demo` hints |
| `DEMO_SEED_ON_BOOT=true` | Seeds demo users on container start |
| `DEBUG=false` | Production mode |
| `DATABASE_URL` | From Render Postgres |
| `SECRET_KEY` | Auto-generated |

`ALLOWED_HOSTS` / CSRF trust use Render’s `RENDER_EXTERNAL_HOSTNAME` / `RENDER_EXTERNAL_URL` automatically.

## Resume / client notes

Safe to say: live **demo** of an India-first HIMS prototype.  
Do **not** say: production hospital deploy, ABDM certified, or replaces commercial HMS.

## Redeploy

Push to `main`, or click **Manual Deploy** in Render. Free Postgres data persists across deploys unless you delete the database.
