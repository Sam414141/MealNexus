# MealNexus

MealNexus is a mess management system for customers, staff, and administrators. The React client lives in [frontend/](frontend/), the FastAPI service in [backend/](backend/), and design and planning material in [designs/](designs/) and [docs/](docs/). Customers can register, sign in using email or an Indian mobile number, view their own dashboard, and sign out. New customers start without a meal plan.

## Local setup on Windows

Use PowerShell, Git, Node.js 20.18 or newer with npm, and Python 3.13 with the Windows Python launcher. Start each terminal in the repository root. PostgreSQL is required for database readiness and online migrations. You can run the frontend, API liveness check and unit tests before configuring it.

### Terminal 1 · API

```powershell
Set-Location .\backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API documentation is at [localhost:8000/docs](http://localhost:8000/docs). The API reads `backend/.env`. Restart the process after changing settings.

### Terminal 2 · Client

```powershell
Set-Location .\frontend
npm.cmd ci
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm.cmd run dev
```

Open [localhost:5173](http://localhost:5173). The home route redirects to `/signin`. Navigation also reaches `/register` and `/customer/dashboard`. Only public client settings belong in `VITE_*`. The shared Axios client uses `VITE_API_BASE_URL`, including the `/api` prefix. If you change the Vite origin, update `CORS_ORIGINS` in the backend environment.

### Local PostgreSQL

Start a local PostgreSQL server. For a fresh development database, run these commands once using an administrator role. Use the PostgreSQL SQL Shell or put the PostgreSQL `bin` directory on PATH for PowerShell.

```powershell
psql -h localhost -U postgres -d postgres
```

At the psql prompt, create a local development role and database. The password command prompts privately.

```sql
CREATE ROLE mealnexus LOGIN;
\password mealnexus
CREATE DATABASE mealnexus OWNER mealnexus;
\q
```

Edit `DATABASE_URL` in your private `backend/.env` to use `postgresql+psycopg://mealnexus:<encoded-password>@localhost:5432/mealnexus`. URL-encode special characters in the password. Each developer can use a separate local database.

From the backend directory, apply the customer account and session migration before registering:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Open the frontend on localhost when the API URL uses localhost so both use the same cookie site. The browser stores an HttpOnly session cookie. Sessions expire after 12 hours, or 30 days with Remember me. Sign-out revokes the current session. Use HTTPS for shared environments and review proxy settings and distributed rate limiting before deployment.

### Verification

With the API running, use a third PowerShell terminal.

```powershell
Invoke-RestMethod http://localhost:8000/api/health
Invoke-RestMethod http://localhost:8000/api/health/database
```

Both endpoints return `{"status":"ok"}` on success. The database check executes `SELECT 1` and returns HTTP 503 when the database is unavailable. The liveness endpoint stays available independently.

```powershell
Set-Location .\frontend
npm.cmd test
npm.cmd run build
Set-Location ..\backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
```

Frontend smoke tests render the account routes and the unknown-route page. Backend tests cover health, CORS, validation, customer isolation, session expiry and sign-out. The initial migration creates only customers and customer sessions. Its downgrade removes those tables and their data. Review and back up a populated database before considering a rollback.

## Phase 1 — Requirements and planning

Place the original requirements documents in [docs/](docs/). The originals were linked in the planning chat and were unavailable when this ZIP was created.

- **MealNexus_SYSTEM.md** — System requirements, roles, modules, and business rules.
- **MealNexus_UI_Design_Brief_for_Stitch.md** — Screen inventory, design guidance, and Stitch prompts.
- [docs/business-rules/](docs/business-rules/) — Supporting notes and decisions. Keep outstanding items marked as pending, including exact meal-service timings, cancellation exceptions, and remaining delivery details. The database schema still needs approval.

## Phase 2 — Stitch and Figma

1. Use the system requirements as project context and the UI brief as the starting point for Stitch. Begin with customer screens C01–C06, then continue with the remaining customer, staff, and admin screens. Use mock data and keep pending policies provisional in the prototype.
2. Save Stitch drafts in [designs/stitch/](designs/stitch/). Refine the screens and prototype in Figma. Keep editable Figma files or a link to the design in [designs/figma/](designs/figma/).
3. Review the customer, staff, and admin flows in Figma. Save approved exports under [customer](designs/exports/customer/), [staff](designs/exports/staff/), and [admin](designs/exports/admin/).
