# MealNexus project

[Figma](https://www.figma.com/design/7jkTbt59UJVagTK2p6bRqm/MealNexus?node-id=0-1) | [Setup](README.md) | [Rules](AGENTS.md)

## Functions

- Customer: account, dashboard, meal plans, checkout, scheduling/skips, menu, orders, history, notifications and profile.
- Staff: kitchen queue, attendance and takeaway/tiffin handover.
- Admin: users, plans, menu, scheduling, credit review, timings, payments, inventory and reports.

## Current progress

- Chunk 1: customer and admin authentication, protected dashboards and sessions.
- Chunk 2: meal plans, Razorpay Test Mode and counter payments, activation, upcoming/pending dashboard and admin history. Migration 0004 applied locally. Branch feature/meal-subscriptions, implementation commit b6f178b.
- Chunk 3: calendar, single/range skips, rolling bookings, cutoff worker, credit ledger, dashboard balance and restricted admin credit review. Migration 0005 applied locally with approval. Branch feature/meal-calendar.
- Chunk 3 checks: 20 automated tests, build, PostgreSQL cutoff/concurrency and credit review checks, customer/admin browser flows and phone/tablet/desktop layouts passed using disposable data. Dependency audit and governance checks passed.
- Local demo scheduler and database health verified. Real-time cutoff test in disposable PostgreSQL passed (one debit, no duplicate, skip preserved).
- Chunk 3 pre-push: Gitleaks history/index, local credential checks, npm audit and Trivy npm lockfile clean. Python pip check passed (Trivy did not scan Python manifests). Native Semgrep did not complete on Windows; independent local rule checks were clean.
- Chunk 4: daily menu catalog/publishing, cart, separate counter/Razorpay Test Mode food orders, meal details and customer order/credit history. Migration 0006 applied locally with approval. Branch feature/menu-orders.
- Chunk 4 checks: 27 automated tests and build passed; isolated PostgreSQL migration, menu publication, cart, counter confirmation, history and credit isolation verified. Figma food image export remains pending.
- Chunk 4 pre-push: Gitleaks, credential checks, npm audit and Trivy npm lockfile clean. Native Semgrep again did not complete; independent review of both local rules found no issues.
- Local preview uses API port 8002 through the ignored frontend environment override; database health 200.
- Chunk 5: staff role and admin provisioning, committed kitchen queue, manual attendance, code-verified pickup and assigned tiffin dispatch/delivery/problem recording. Migration 0007 applied locally with approval. Branch feature/staff-operations.
- Chunk 5 checks: 32 automated tests, build, isolated PostgreSQL migration/concurrent attendance checks and responsive staff browser workflows passed.
- Local staff login verified; credentials stored in ignored local ENV. Legacy API port 8000 retired; current port 8002 has database health 200.
- Chunk 5 pre-push: Gitleaks history/index, local credential check, npm audit and Trivy npm lockfile clean. Native Semgrep did not complete on Windows; independent local rule checks found no issues.

- Chunk 6: admin overview, user and staff access controls, editable plans, subscription balances, saved timing proposals, combined transactions, ingredient stock ledger and monthly reports with CSV export. Migration 0008 applied locally with approval, branch feature/admin-controls.
- Chunk 6 checks: 41 automated tests, build, dependency checks, isolated PostgreSQL upgrade/downgrade/concurrent stock edits, and desktop/tablet/phone preview passed. Local API port 8002 database health and all seven authenticated admin endpoints returned 200.
- Chunk 6 pre-push: 41 tests and build passed. Gitleaks, credential checks, npm audit, Trivy npm lockfile and Python OSV advisory checks clean (local pip upgraded to 26.3.1). Native Semgrep timed out; independent checks of both local rules and all 14 admin route guards passed.
- Chunk 7: customer profile/address, password change with session revocation, SMTP-ready customer recovery, in-app reminders and transaction/meal notifications with read state, and CI workflow. Migration 0009 applied locally with approval after isolated PostgreSQL tests. Branch feature/final-integration.
- Chunk 7 checks: 51 automated tests (including PostgreSQL upgrades/downgrades, connected customer/admin/staff flows and concurrent one-time recovery), frontend build, npm audit and responsive profile/notification workflows passed. Local API health, admin and staff sign-in verified after migration; scheduler enabled. CI runs on feature branches; live SMTP delivery remains unconfigured.
- Chunk 7 pre-push: 51 tests, build, governance, Gitleaks history/index, local credential checks, npm audit, Trivy npm lockfile and Python OSV checks passed. Native Semgrep timed out; independent checks of both local rules and the seven new endpoint guards passed. First GitHub CI backend job passed; frontend SSR tests corrected for Node 22 module resolution.
- Main integration (PR #2): Chunks 1–3 are already in main; Chunks 4–7 approved for merge by the owner with an explicit teammate-review waiver. Final 51 tests, build, PR CI, Gitleaks, credential checks, npm audit, Python OSV and Trivy npm scan passed. Windows Semgrep timed out; both independent rule checks passed. Local migration 0009 and API/database health 200 verified.
- Email readiness (feature/email-notifications): Brevo SMTP, verified opt-in email alerts, durable delivery queue and retries. Migration 0010 applied locally with approval; API/database health 200. 56 automated tests, build, dependency checks and responsive email settings passed. Brevo accepted both approved verification/payment test emails using disposable data, verification and opt-in passed, and the queue prevented duplicate delivery. Local API restarted with SMTP enabled; recipient inbox confirmation pending.
- Shared green fork cursor across sign-in, customer, admin and staff pages; native typing, busy and disabled cursors remain available. All 30 frontend route tests, build, audit and responsive browser cursor checks passed.
- Password recovery accepts registered email addresses only and shows a completed request state with retry instead of a permanently disabled button. Nine related backend tests, 30 frontend route tests, build and responsive browser checks passed.
- Meal timing policy (feature/meal-timings): effective-dated admin lunch schedules, two-hour cutoff and one-hour reminder. All 29 backend tests (including migration/concurrent PostgreSQL scheduling), 30 frontend route tests, build, audit and admin/customer preview passed. After approved, verified local backup and migration 0011, six open bookings updated and existing records preserved; nine targeted tests, admin timing endpoints and database health 200 passed.
- Meal timings security checks: Gitleaks, private credential checks, Trivy npm scan, npm audit, Python OSV and pip check passed. Native Semgrep timed out; both independent rule checks found zero issues. Private ENV files and backup excluded.
- QR attendance (feature/qr-attendance): customer QR generation, staff camera/scanner verification with manual fallback, and responsive staff sidebar. Migration 0012 applied locally with approval; API database health 200. All 62 automated tests, including isolated PostgreSQL concurrency tests, and desktop/tablet/phone browser checks passed. Physical camera scanning remains to be checked on a device.
- Subscription payment rules: unpaid requests moved out of the subscription model, active-plan purchases blocked and concurrent confirmations serialized. With owner approval, backed up local PostgreSQL, removed two verified unpaid records and applied migration 0013; both paid subscriptions and existing bookings preserved. All 63 automated tests, build, npm audit and desktop/tablet/phone browser checks passed.
- Service preferences: checkout defaults, cutoff-locked daily overrides, free demo tiffin and admin-managed delivery PIN codes. Migration 0014 applied with approval and a verified backup; existing subscriptions, bookings and credits preserved. All 67 automated tests, build, npm audit and responsive checkout/admin/daily preference workflows passed. Configure eligible PIN codes in Delivery Settings.
- Shared toasts across all workspaces, including new customer notifications, payments and attendance. Login copy simplified and login/registration errors use toast-only feedback. Final checks: 35 backend and 32 frontend tests, build, responsive workflows, Gitleaks, Semgrep (72 files), Trivy npm, npm audit, Python OSV and pip check passed.

- Mobile UI cleanup (items 1–8): compact role navigation, priority meal/QR, responsive tables, fixed checkout/cart actions, clearer calendar and staff attendance/kitchen layouts. Verified at phone, tablet and desktop widths with disposable data, including manual attendance. Pre-push: 32 frontend tests, build, governance, Gitleaks, Trivy npm and npm audit passed. Native Semgrep stalled on Windows; independent review of both local rules found zero issues across 87 source files.
- Menu photos: optional JPEG, PNG or WebP uploads, validated and resized on the server, with immutable photo references in published menus. Migration 0015 applied locally with approval and verified backup; existing records preserved. API upload and responsive rendering passed; browser file-picker automation timed out. Pre-push: 37 backend tests, 32 frontend tests, build, governance, Gitleaks, Trivy npm, npm audit, Python OSV and pip check passed. Native Semgrep stalled; independent local rule checks found zero issues across 89 source files.
- Sign-in and registration share the Annapurna Mess thali artwork, alongside the form on desktop and behind it on phones. Responsive browser checks, build, final Gitleaks and Trivy scans passed; both local Semgrep rules independently reviewed across 90 files with zero issues.

- Cursor: slender silver four-tine fork. Frontend tests (32), build, Gitleaks, Trivy npm and npm audit passed; Semgrep produced no report, independent rule search found zero matches.

- Removed link and navigation underlines, preserving keyboard focus indicators. Frontend tests (32), build, Gitleaks, Trivy npm and npm audit passed; Semgrep returned no report and independent local rule search found zero matches.

- Code style: ESLint checks JavaScript, JSX, React hooks and whitespace. Ruff checks Python source, migrations, scripts and tests. CI runs both before tests; local lint, 32 frontend tests, 28 backend tests (9 PostgreSQL tests reserved for CI), build, Gitleaks, Trivy npm, npm audit and pip check passed. Semgrep returned no report; independent rule review found zero issues. ESLint 9 matches local Node 20.18; upstream support has ended.
- Dependency review: Pillow 13.0.0 has moderate advisory GHSA-rr9w-vmjp-9cg9 for ImageMath, which the application does not use. No fixed release is available; track the advisory.

## Key rules

- Plans: Starter ₹1,350/15 credits/20 days, Standard ₹2,400/30/40, Extended ₹3,375/45/60.
- Create subscriptions only after confirmed payment; unpaid checkout requests stay separate. Block purchases during an active plan and reject overlaps with paid plans. Upcoming plans start on the selected date. Captured conflicting payments require admin review. Keep regular paid orders separate.
- Lunch defaults to 13:00–15:00 IST; cancellation cutoff 11:00, reminder 10:00. Admin timing changes take effect on future dates with a fixed two-hour cutoff. Rolling seven-day bookings and planned skips stay within validity. Charge once after cutoff; eligible skips preserve credits without extending validity. Restore only a proven erroneous debit. Attendance never charges again.
- Worker starts prospectively and settles existing due bookings on restart. Unrecorded past meals receive no automatic debit.
- Customer sees own data. Admin provisioning is separate. Administrators can deactivate customers/staff and revoke sessions; admin accounts are protected. Plan edits apply to new purchases only.
- Regular food orders use published prices and immutable receipt lines, with independent payment confirmation. Subscription customers choose dine-in, takeaway or free demo tiffin delivery at checkout and may change individual meals through the cutoff. All modes use one credit. Admins enable eligible delivery PIN codes; checkout and daily changes use the saved profile address. Confirmed defaults and saved deliveries retain their address snapshots when a PIN code is disabled.
- Staff use existing revocable sessions. Only charged eligible dine-in bookings can be verified, including the final charged credit. QR passes are hashed, session-bound and expire within two minutes; QR and manual verification share the same attendance record. Staff verify takeaway by pickup code and record tiffin dispatch, delivery or problems. Delivery problems preserve the recorded debit.

- Stock edits record quantities, thresholds, reasons and administrators; automatic ingredient deductions await recipe rules. Report revenue counts confirmed receipts only. Admins schedule future lunch timings with a preserved schedule history.

- Customer recovery uses expiring hashed, single-use email tokens. Password changes revoke sessions. Alerts derive from confirmed transactions/ledger and the scheduler.

## Next

Before deployment: confirm test emails arrived, complete user sign-off, production infrastructure, HTTPS and verified backups. Finalize cancellation/refunds and recipe stock policies. Live payments/webhooks remain pending.
