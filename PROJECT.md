# MealNexus project

[Figma](https://www.figma.com/design/7jkTbt59UJVagTK2p6bRqm/MealNexus?node-id=0-1) | [Setup](README.md) | [Rules](AGENTS.md)

## Functions

- Customer: account, dashboard, meal plans, checkout, scheduling/skips, menu, orders, history, notifications and profile.
- Staff: kitchen queue, attendance and takeaway/tiffin handover.
- Admin: users, plans, menu, scheduling, credit review, timings, payments, inventory and reports.

## Current progress

- Chunk 1: customer and admin authentication, protected dashboards and sessions.
- Chunk 2: meal plans, Razorpay Test Mode and counter payments, activation, upcoming/pending dashboard and admin history. Migration 0004 applied locally. Branch feature/meal-subscriptions, implementation commit b6f178b.
- 16 tests and build passed. Real Razorpay mock failure/retry/success, counter confirmation, PostgreSQL migrations and browser flow verified. Figma layouts reviewed visually. Exact asset match unverified.

## Key rules

- Plans: Starter ₹1,350/15 credits/20 days, Standard ₹2,400/30/40, Extended ₹3,375/45/60.
- Confirm payment before activation. Reject overlaps. Upcoming plans start on the selected date. Keep regular paid orders separate.
- Charge once at cutoff. Eligible skips preserve credits without extending validity. Attendance never charges again.
- Customer sees own data. Admin provisioning is separate.

## Next

Review and merge Chunk 1/2. Build calendar, skips and credit ledger, then staff/menu/orders and admin controls.

Pending: meal timings, cancellation/delivery rules, preferences, password recovery, reminders, inventory/reports, webhook/refund/live payments and CI/deployment. Update this file after milestones.
