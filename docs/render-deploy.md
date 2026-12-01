# Deploy HIMS demo on Render (no local Docker)

Your PC does **not** need Docker Desktop. Render runs the free web service; Postgres is on **Neon** because this Render workspace already uses its one free DB (`pushkaralu-db-ujmq`).

## One-time setup

1. Push this repo to GitHub (`main`).
2. Open [https://dashboard.render.com](https://dashboard.render.com) → **Blueprints** → **hims**.
3. Click **Manual sync** → approve the plan (creates web service `hims-demo` only).
4. When prompted for `DATABASE_URL`, paste the Neon connection string (Neon console → project **hims-demo** → Connection details). Use `sslmode=require`.
5. Wait for the first deploy (5–15 minutes). Free tier spins down after idle; first load can be slow.

### If sync failed with “cannot have more than one active free tier database”

That is expected if `pushkaralu-db-ujmq` still exists. Current `render.yaml` no longer creates a Render Postgres — Manual sync again after pulling latest `main`.

## After deploy

- URL: check the `hims-demo` service page (usually `https://hims-demo.onrender.com`).
- Demo password: `ChangeMeDemo!2026` (`DEMO_SEED_PASSWORD`).
- Try `receptionist` → Register / Queue / Billing, or `doctor` → EMR / OT / AI.

## Env vars (already in blueprint)

| Key | Purpose |
|---|---|
| `DEMO_MODE=true` | Amber demo banners + public `/api/v1/demo` hints |
| `DEMO_SEED_ON_BOOT=true` | Seeds demo users on boot |
| `DEBUG=false` | Production mode |
| `DATABASE_URL` | From Render Postgres |
| `SECRET_KEY` | Auto-generated |

`ALLOWED_HOSTS` / CSRF trust use Render’s `RENDER_EXTERNAL_HOSTNAME` / `RENDER_EXTERNAL_URL` automatically.

## Resume / client notes

Safe to say: live **demo** of an India-first HIMS prototype.  
Do **not** say: production hospital deploy, ABDM certified, or replaces commercial HMS.

## Redeploy

Push to `main` (changes to `render.yaml` or app code), or **Manual Deploy** on the service. Free Postgres data persists across deploys unless you delete the database.
