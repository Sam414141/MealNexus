# MealNexus

Mess management for customers, staff and admins using React/Vite, FastAPI and PostgreSQL. See [PROJECT.md](PROJECT.md) for features and progress, and [AGENTS.md](AGENTS.md) for rules.

## Local setup (Windows)

Install Git, Node.js 20.18+, Python 3.13 and PostgreSQL. Create a local mealnexus role/database.

Backend, from repo root:

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set DATABASE_URL in .env. For payments, put RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET (test keys) in razorpay-keys.env. Keep both files private.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend, in another terminal:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

[App](http://localhost:5173) | [API docs](http://localhost:8000/docs)

Register, choose a meal plan, and use Razorpay Test Mode or pay at the counter. Admins confirm counter receipts. Local test admin credentials are in backend/.env.admin-local if already provisioned.

## Checks

Run npm test and npm run build in frontend. In backend run the virtual environment's python -m pytest -q, pip check and alembic upgrade head --sql. From root run python scripts/check_governance.py.

Use feature branches and reviewed pull requests.
