# IoT Dashboard — Backend (FastAPI + PostgreSQL)

Serves device records, status and change history to the React dashboard.

```
React (Vite, :5173)  ──JSON──▶  FastAPI (:8000)  ──SQL──▶  PostgreSQL (:5432, db "iot_dashboard")
```

## Setup (Windows, run from this `backend/` folder)

```powershell
py -m venv .venv                                   # once
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env                             # then put your postgres password in DB_PASSWORD
.venv\Scripts\python -m scripts.init_db            # creates the DB + tables, loads the 100,114-row CSV
.venv\Scripts\python -m scripts.create_user you@example.com --name "Your Name" --role admin
.venv\Scripts\python -m uvicorn app.main:app --reload
```

Then open <http://localhost:8000/docs> for the interactive API docs.

From the project root, `npm run api` starts the backend and `npm run dev` starts the frontend.
Vite proxies `/api` to the backend. If the backend isn't running, the dashboard falls back to the
bundled CSV and shows a "read-only snapshot" banner.

`scripts.init_db --reset` drops and reloads the device data and wipes device history. User accounts are kept.

## Users and sign-in

Every endpoint except `/api/health` needs a signed-in user. The frontend sends a bearer token
(a JWT signed with `JWT_SECRET` from `.env`, valid for 8 hours) that it gets from `POST /api/auth/login`.

| Role | Can |
|---|---|
| `admin` | read everything, change devices |
| `operator` | read everything, change devices |
| `viewer` | read only (write endpoints return 403) |

Manage accounts with `scripts.create_user` (or `npm run api:user -- ...` from the project root):

```powershell
.venv\Scripts\python -m scripts.create_user ops@example.com --name "Ops Team" --role operator
.venv\Scripts\python -m scripts.create_user ops@example.com --reset-password
.venv\Scripts\python -m scripts.create_user ops@example.com --disable     # or --enable
.venv\Scripts\python -m scripts.create_user --list
```

- Passwords are stored as bcrypt hashes and must be 8–72 bytes long.
- After 5 wrong passwords in 5 minutes, that user ID is locked for 5 minutes.
- Device history records the username of whoever made each change.
- On `/docs`, click **Authorize** and sign in to try the protected endpoints.

## Database tables

| Table | Holds |
|---|---|
| `devices` | One row per device (primary key `device_id`), every column of `public/master-dataset-100114.csv` |
| `device_status_history` | One row per status/security/applet change: old value, new value, when, by whom, note |
| `users` | Sign-in accounts: user ID, display name, role, bcrypt password hash, active flag, last login |

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | DB connectivity + device count (no sign-in needed) |
| POST | `/api/auth/login` | `{username, password}` → bearer token + user |
| GET | `/api/auth/me` | The signed-in user |
| GET | `/api/devices` | Filtered, paginated list (`search`, `customer`, `deviceType`, `city`, `issueCategory`, `status`, `security`, `appletAction`, `page`, `pageSize`) |
| GET | `/api/devices/export.csv` | Every (filtered) device in the dashboard's CSV format. The frontend loads this on startup |
| GET | `/api/devices/{id}` | One device |
| POST | `/api/devices/{id}/applet-upgrade` | Upgrade one device's SIM applet (`targetVersion`); writes history |
| POST | `/api/devices/applet-upgrade/bulk` | Upgrade the first `count` pending devices; writes history |
| PATCH | `/api/devices/{id}` | Change `status` / `security` (+ optional `note`); writes history |
| GET | `/api/devices/{id}/history` | That device's change history, newest first |
| GET | `/api/analytics/summary` | All KPI/chart counts in one call; accepts the same filters as `/api/devices` |
| GET | `/api/analytics/issues?category=…` | Devices per city / customer for the given issue categories |

JSON keys are camelCase to match the frontend's `MasterRecord` type.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

Tests use a temporary SQLite file loaded with the real CSV, so they don't need PostgreSQL running.

## Hosting online (Neon + Render + Vercel)

| Piece | Service | Free tier notes |
|---|---|---|
| Database | [Neon](https://neon.tech) PostgreSQL | 0.5 GB; the dataset uses ~40 MB |
| Backend | [Render](https://render.com) web service, set up from `render.yaml` | Sleeps after 15 min idle; the first request after that takes ~1 min |
| Frontend | Vercel (unchanged) | Needs `VITE_API_BASE_URL` |

1. **Neon:** create a project (region: Asia Pacific / Singapore) and copy its connection string.
   Save it as one line in `backend/.env.neon` (git-ignored): `DATABASE_URL=postgresql://...`
2. **Load data + create a user in Neon** (PowerShell, from `backend/`):
   ```powershell
   $env:DATABASE_URL = (Get-Content .env.neon) -replace '^DATABASE_URL=', ''
   .venv\Scripts\python -m scripts.init_db
   .venv\Scripts\python -m scripts.create_user admin --role admin
   Remove-Item Env:DATABASE_URL
   ```
3. **Render:** New → Blueprint → this repo. Enter `DATABASE_URL` (the Neon string) and
   `CORS_ORIGINS` (e.g. `["https://your-site.vercel.app"]`). Check
   `https://<service>.onrender.com/api/health` shows 100114 devices.
4. **Vercel:** Settings → Environment Variables → `VITE_API_BASE_URL` =
   `https://<service>.onrender.com`, then redeploy.
