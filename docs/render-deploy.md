# Deploy HIMS demo on Render (no local Docker)

Your PC does **not** need Docker Desktop. Render builds with the native Python runtime and compiles the React SPA during `buildCommand`.

## One-time setup

1. Push this repo to GitHub (`main`).
2. Open [https://dashboard.render.com](https://dashboard.render.com) → **New** → **Blueprint**.
3. Connect `Karuturinoushikajay/hims-software` (or your fork).
4. Click **Deploy Blueprint** / approve the plan (creates free Postgres `hims-demo-db` + web `hims-demo`).
5. Wait for the first deploy (5–15 minutes). Free tier spins down after idle; first load can be slow.

### If Blueprint shows a red X / empty Resources

The first sync failed before creating services. Fix:

1. Open **Blueprints** → **hims** → **Syncs**.
2. Click **Manual sync** (top right) and **approve** the plan if asked.
3. Open **Resources** — you should see `hims-demo` and `hims-demo-db`.
4. Open `hims-demo` → wait until status is **Live**, then use the `.onrender.com` URL.

Each workspace can only have **one free Postgres**. If sync fails for that reason, delete the old free DB (or rename/use a paid plan) and Manual sync again.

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
