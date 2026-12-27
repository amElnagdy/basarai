# Basar AI

Multi-brand social image generator. Built with Next.js 15, FastAPI, and Supabase.

## Quick Start (Docker)

Get the app running in 5 steps. You need **Docker**, **make**, **Node.js/npm** (for the Supabase CLI in step 4), a **Supabase project**, and a **Clerk** application.

### 1. Clone and enter the repo

```bash
git clone <repo-url> && cd basarai
```

### 2. Get your Supabase and Clerk credentials

From the [Supabase Dashboard](https://supabase.com/dashboard) → your project → **Settings → API**, grab:

| Value | Where to find it |
|-------|-----------------|
| **Project URL** | Settings → API (e.g. `https://xxxxx.supabase.co`) |
| **Secret key** | Settings → API → Project API keys (reveal) |

Supabase is the database, storage, and vault. Auth is Clerk. From the [Clerk Dashboard](https://dashboard.clerk.com) → **API Keys** (Frontend API host is under Advanced):

| Value | Where to find it |
|-------|-----------------|
| **Publishable key** | `pk_test_…` / `pk_live_…` |
| **Secret key** | `sk_test_…` / `sk_live_…` |
| **Issuer** | `https://<frontend-api-host>` |

### 3. Create your env files

```bash
# Backend
cp backend/.env.example backend/.env

# Frontend
cp frontend/.env.local.example frontend/.env.local
```

Edit **`backend/.env`** — fill in Supabase and Clerk values:

```bash
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_SECRET_KEY=sb_secret_...
CLERK_SECRET_KEY=sk_test_...
CLERK_ISSUER=https://<frontend-api-host>
CLERK_AUTHORIZED_PARTIES=http://localhost:3001,http://localhost:3000
ADMIN_EMAILS=you@example.com
```

`CLERK_AUTHORIZED_PARTIES` must include the origin the browser actually uses (`http://localhost:3001` under `make up`, `http://localhost:3000` for `npm run dev`, the HTTPS origin in production).

Edit **`frontend/.env.local`**:

```bash
NEXT_PUBLIC_SUPABASE_URL=https://xxxxx.supabase.co
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_test_...
CLERK_SECRET_KEY=sk_test_...
NEXT_PUBLIC_CLERK_SIGN_IN_URL=/login
NEXT_PUBLIC_CLERK_SIGN_UP_URL=/signup
NEXT_PUBLIC_CLERK_SIGN_IN_FALLBACK_REDIRECT_URL=/brands
NEXT_PUBLIC_CLERK_SIGN_UP_FALLBACK_REDIRECT_URL=/brands
```

### 4. Set up the database

Install the [Supabase CLI](https://supabase.com/docs/guides/cli/getting-started), then log in and push migrations:

```bash
supabase login
supabase link --project-ref <your-project-ref>
supabase db push --remote
```

> **CLI version**: Supabase CLI 3 pushes to a local database unless you pass `--remote`. On version 2, run `supabase db push` without it.

> **Where is my project ref?** It's in your Supabase Dashboard URL: `supabase.com/dashboard/project/<project-ref>`

The migrations also create the public `brand-assets` storage bucket, so there is nothing to create by hand.

Then add one setting in Clerk: **Sessions → Customize session token**, so the backend can read the email. Every account needs it, not only the admin: without it, logging in sends you straight back to the login page.

```json
{ "email": "{{user.primary_email_address}}" }
```

The rest of a new Clerk app's default settings work as they are. If you changed them, check that:

- **User & authentication:** sign-up with email and with password are on, and phone and username are not required. The sign-up form only collects email and password.
- **Email verification link** is optional. With it off (the default), Basar emails a 6-digit code. If you turn it on, also turn **Require the same device and browser** off on development instances, because browser tracking protection can break the link there. Keep it on in production.
- **Organizations** are off, or membership is optional. If membership is required, sign-in ends on a 404 at `/login/tasks`.

### 5. Build and run

```bash
make up
```

The app is now running at **http://localhost:3001**.

Sign up with the email you put in `ADMIN_EMAILS` to get the admin page.

Check health: `make health` | View logs: `make logs`

> **Port**: The app is mapped to host port `3001` by default. Override with `make up APP_PORT=<port>`. If you change the port, also update `CORS_ORIGINS` in `backend/.env` to match.

### If your fork is older

Clerk and Supabase changed their defaults in late 2026, and forks made before this repo caught up fail on new accounts: "This app uses an outdated version of Clerk", a sign-up error about `email_link`, or `permission denied for table profiles`. Bring your fork up to date from inside its folder, then rebuild:

```bash
gh repo sync <your-username>/basarai
git pull
supabase db push --remote
make restart
```

---

## Local Development (without Docker)

For active development with hot-reload, run the backend and frontend directly.

### Prerequisites

- Node.js 20.9+ (required by Next.js 15 and Clerk Core 3)
- Python 3.13+
- [Supabase CLI](https://supabase.com/docs/guides/cli/getting-started)

### Backend

```bash
cd backend
cp .env.example .env   # fill in Supabase and Clerk credentials (see step 2 above)
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend

```bash
cd frontend
cp .env.local.example .env.local   # fill in Clerk + Supabase URL (see step 2 above)
npm install
npm run dev
```

## Makefile Commands

| Command | Description |
|---------|-------------|
| `make build` | Build Docker image |
| `make up` | Build and run container |
| `make down` | Stop and remove container |
| `make logs` | Tail container logs |
| `make restart` | Restart container |
| `make shell` | Shell into running container |
| `make health` | Check container health |
| `make clean` | Remove container and image |
| `make dev` | Show local dev instructions |
| `make dev-backend` | Run backend locally |
| `make dev-frontend` | Run frontend locally |
| `make lint` | Lint backend + frontend |
| `make test` | Run backend tests |

See [docs/docker.md](docs/docker.md) for full Docker/deployment details.
