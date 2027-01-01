# MealNexus

Mess management for customers, staff and admins using React/Vite, FastAPI and PostgreSQL. See [PROJECT.md](PROJECT.md) for features and progress, and [AGENTS.md](AGENTS.md) for rules.

## Local setup (Windows)

Install Git, Node.js 20.18+ (Node 22 matches CI), Python 3.13 and PostgreSQL. Start PostgreSQL locally.

Backend, from repo root:

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

For a fresh Windows database, run the [local setup helper](backend/scripts/setup_local_postgres.py) from the backend directory:

```powershell
.\.venv\Scripts\python.exe scripts/setup_local_postgres.py
```

Enter the local PostgreSQL administrator password in the private dialog. The helper creates the MealNexus role and database as needed, verifies access and saves the connection to backend/.env. For an existing setup, check DATABASE_URL in backend/.env instead. Stop the API and back up an existing database before migrating. Keep backups outside Git.

For payments, put RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET (Test Mode keys) in backend/razorpay-keys.env. Keep environment files private.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
$env:MEAL_SCHEDULER_ENABLED="1"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend, in another terminal:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

[App](http://localhost:5173) | [API docs](http://localhost:8000/docs) | [Database health](http://localhost:8000/api/health/database)

A healthy database check returns HTTP 200. If it returns 503, check that PostgreSQL is running and the private connection settings are correct.

Register, choose a meal plan, and use Razorpay Test Mode or pay at the counter. Unpaid checkout requests are separate from subscriptions. Admins confirm counter receipts; online payments require verified capture. Customers can purchase another plan after their active plan expires. Local test admin credentials are in backend/.env.admin-local if already provisioned.

For scheduling, open Meal Calendar after payment. Lunch defaults to 13:00–15:00 IST; skip by 11:00 IST to preserve a credit, with a 10:00 reminder. Admins schedule future changes under Service Timings, maintaining the two-hour cutoff and one-hour reminder. The worker runs every 30 seconds and charges once after cutoff; plan validity stays fixed. Stop the worker before applying migration 0011, which updates eligible open bookings and retains historical, settled or already-reminded booking snapshots.

In Menu Management, admins publish the Subscription Menu and Regular Menu separately for each date. The customer Menu shows Today's Subscription Meal above the Regular Menu when the backend confirms an active plan and a subscription publication exists. Regular dishes can be ordered from the same page and paid for at the counter or in Razorpay Test Mode. Admins confirm counter receipts in Regular food orders.
Regular orders and pending payments close at lunch end; paid pickups continue afterward. Cancel unpaid orders in Meal History. For eligible paid purchases, open Purchase History and choose Request refund. Administrators approve or reject requests under Payments & Reports → Refunds. Subscription refunds require zero used credits. Approval suspends fulfillment. Return money manually at the counter or in Razorpay Test Mode, then record the unique cash receipt or processed Razorpay refund ID. Recorded refunds reduce net revenue; no automatic money movement occurs.
Admins can optionally upload, replace or remove dish photos (JPEG, PNG or WebP, up to 2 MB). Publish or republish to display the photo in the customer's menu and ordering screens.

Subscription checkout offers dine-in, takeaway and free demo tiffin delivery, each using one credit per lunch. Admins enable serviceable PIN codes in Delivery Settings. Customers save an eligible address in Profile and select their default mode at checkout or change individual meals in Meal Details through the cutoff. Confirmed defaults and saved delivery addresses are retained when a PIN code is disabled.

Admins create staff accounts from Users & Staff. Customers can show a two-minute attendance QR from their dashboard or meal details for today's charged dine-in booking. Staff open Verify Meal and scan with a camera or QR scanner, or use manual verification. Camera scanning requires localhost or HTTPS and camera permission. Staff mark each meal Prepared or confirm Mark all as ready, verify takeaway pickup codes and record tiffin dispatch and delivery. Attendance and handover never deduct another credit.

Admin Overview shows operational totals and low-stock alerts. Users & Staff manages customer/staff access, Plans & Subscriptions edits the plan catalog, Service Timings schedules future lunch hours, and Payments & Reports includes transactions, refunds, optional manual ingredient stock and CSV monthly reports.

Customers can edit their profile/address, view and mark in-app notifications, and change their password. Staff/admin can change their password from their workspace. Customer email recovery and optional verified-address email alerts require SMTP settings in the private backend/.env.smtp-local (see .env.example). Configure a verified Brevo sender, SMTP login and SMTP key using smtp-relay.brevo.com, port 465, SSL. Set EMAIL_NOTIFICATIONS_ENABLED=1 and PASSWORD_RESET_ORIGIN to the frontend origin (HTTPS in production). Customers verify their address and opt in from Profile. Queued alerts retry temporary SMTP failures; a crash after SMTP accepts an email can cause repeated delivery. Recovery and delivery tests use synthetic mail.

On the existing local preview, the ignored frontend override points to API port 8002. Use that port for Uvicorn on this machine.

## Windows demo and phone HTTPS

After installing the backend and frontend dependencies and applying migrations, run from the repository root:

```powershell
.\backend\.venv\Scripts\python.exe .\scripts\mobile_https.py --local-only
```

This starts both servers. Open [the desktop preview](http://127.0.0.1:5173/signin). The frontend proxies /api to the loopback backend on port 8002. Set MEAL_SCHEDULER_ENABLED=0 in the launcher terminal if you are using a database where you do not want automatic credit deductions.

For a phone demo, stop the existing preview, install [mkcert](https://github.com/FiloSottile/mkcert#installation) and connect both devices to the same trusted Wi-Fi.

```powershell
mkcert -install
mkcert -CAROOT
.\backend\.venv\Scripts\python.exe .\scripts\mobile_https.py
```

Install only rootCA.pem from the displayed mkcert directory as a CA on the test phone. Keep the private key on the PC. Open the printed mobile HTTPS address (default port 5174), then allow camera access in Staff → Verify Meal. The desktop URL stays available when Wi-Fi disconnects. When the IP changes, the launcher reissues the certificate using the same CA, updates the API's allowed origins and prints the new URL.

Use Ctrl+C to stop the preview. Choose free ports with --local-port 5176 --port 5175 --api-port 8003 if a port is busy. Keep this development preview on a trusted private network.

## Checks

Run npm run lint, npm test and npm run build in frontend. From root run .\backend\.venv\Scripts\python.exe -m ruff check backend scripts and python scripts/check_governance.py. In backend run the virtual environment's python -m pytest -q, pip check and alembic upgrade head --sql.

The CI workflow runs frontend checks and backend tests on a disposable PostgreSQL service. To run the PostgreSQL tests locally, set MEALNEXUS_TEST_DATABASE_URL to the local development/test PostgreSQL connection string within your private terminal environment; tests create and remove uniquely named schemas. Run from backend.

Use feature branches and reviewed pull requests.
