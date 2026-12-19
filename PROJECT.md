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

## Key rules

- Plans: Starter ₹1,350/15 credits/20 days, Standard ₹2,400/30/40, Extended ₹3,375/45/60.
- Confirm payment before activation. Reject overlaps. Upcoming plans start on the selected date. Keep regular paid orders separate.
- Demo lunch at 13:00 IST, skips through four-hour cutoff, rolling seven-day bookings and planned skips within validity. Charge once after cutoff. Eligible skips preserve credits without extending validity. Restore only a proven erroneous debit with a private admin reason. Attendance never charges again.
- Worker starts prospectively and settles existing due bookings on restart. Unrecorded past meals receive no automatic debit.
- Customer sees own data. Admin provisioning is separate.
- Regular food orders use published prices and immutable receipt lines, with independent payment confirmation. Subscription service preferences, delivery and order timing policies remain provisional.
- Staff use existing revocable sessions. Only charged eligible dine-in bookings can be verified, including the final charged credit. Kitchen progress and handover are separate from attendance and billing. Tiffin assignment/eligibility remains under review; delivery problems preserve the recorded debit.

## Next

Review feature branches; finish Figma asset verification, then admin controls and unresolved service policies.

Pending: meal timings, cancellation/delivery rules, preferences, password recovery, reminders, inventory/reports, webhook/refund/live payments and CI/deployment. Update this file after milestones.
