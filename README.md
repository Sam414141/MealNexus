# MealNexus

Prepaid lunch and food-order management for Annapurna Mess, Kothrud.

- [PROJECT.md](PROJECT.md) — features, progress and next tasks.
- [AGENTS.md](AGENTS.md) — development and security rules.
- [frontend](frontend/) — React, Vite, JavaScript, CSS, React Router and Axios.
- [backend](backend/) — FastAPI, SQLAlchemy, psycopg, PostgreSQL and Alembic.

## Run locally on Windows

Requirements: Git, Node.js 20.18+, Python 3.13 and PostgreSQL. Clone the [private repository](https://github.com/Sam414141/MealNexus), then check out the intended feature branch.

Create a local PostgreSQL role and database named mealnexus using pgAdmin or psql. Keep the password private. Set DATABASE_URL in backend/.env using postgresql+psycopg and the local credentials.

**Backend PowerShell (from repository root)**

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Configure .env before migrating and starting the API.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Frontend PowerShell (from repository root)**

```powershell
cd frontend
npm.cmd ci
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm.cmd run dev
```

Open [app](http://localhost:5173), [API docs](http://localhost:8000/docs) or [database health](http://localhost:8000/api/health/database). Register a test customer to try the account flow. A locally provisioned admin signs in through the same form. Existing test admin credentials are in the ignored backend/.env.admin-local on the original development machine.

## Test payments

Put RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in the ignored backend/razorpay-keys.env file using Test Mode keys. Restart the API after changing them. Live keys are disabled.

Sign in as a customer and choose a plan and date on [Meal Plans](http://localhost:5173/customer/plans). Select Razorpay Test Mode, then use a simulated payment method (for example netbanking and the mock bank's Success/Failure buttons). No real money is charged. Use Resume / check payment for an interrupted checkout. See [Razorpay test instructions](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/#2-test-integration).

Alternatively choose Pay at Mess Counter. An admin confirms receipt on [Payments](http://localhost:5173/admin/payments). Both methods activate the subscription once payment is confirmed and its start date arrives. Automatic webhooks and live payments are future work.

## Checks and collaboration

```powershell
cd frontend
npm.cmd test
npm.cmd run build
cd ../backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
cd ..
py -3.13 scripts/check_governance.py
```

Use feature branches and teammate-reviewed pull requests into main. Configure protected main and required checks where supported. Keep environment files and local credentials out of Git.
