# MealNexus project

[Figma](https://www.figma.com/design/7jkTbt59UJVagTK2p6bRqm/MealNexus?node-id=0-1) is the visual reference. See [README.md](README.md) for setup and [AGENTS.md](AGENTS.md) for rules.

## Functionalities

| Role | Features |
| --- | --- |
| Customer | Account, dashboard, meal plans, checkout, calendar/skips, menu, service preferences, extra food orders, history, notifications and profile |
| Staff | Kitchen preparation queue, attendance verification, takeaway and tiffin handover |
| Admin | Overview, users/staff, subscriptions, menus, scheduling, credit corrections, service timings, payments, inventory and reports |

## Current progress (19 Dec 2026)

- Foundation working locally with PostgreSQL. Chunk 1 customer registration, sign-in, protected dashboard, sign-out and minimal admin sign-in/dashboard implemented.
- Last verified remote branch: feature/customer-signin at 0911f78. Teammate review/merge is pending verification.
- Local branch: feature/meal-subscriptions. Chunk 2 includes meal plans, checkout, Razorpay Test Mode and counter payments, payment history, and the activated dashboard. Local migration 0004_razorpay_payments was applied and existing subscriptions were preserved.
- Verification: 9 backend and 7 frontend tests passed. PostgreSQL migration round trips and overlap protection passed. Actual Razorpay mock-bank failure, dismissal, resume, success, capture and dashboard activation passed. Admin history and counter confirmation also passed.
- Dashboard displays confirmed upcoming plans and pending payment requests alongside any active plan. Credits for an upcoming plan become usable on activation.
- Updated Figma frames 65:1904 (plans), 65:2946 (checkout) and 65:5327 (payments) were reviewed in the browser. The MCP quota prevented detailed asset extraction. Layouts use existing styles and icons; exact asset matching remains unverified.

## Core rules

- Customer sees only their own records. Public signup creates customers. Admin provisioning is authorized separately.
- Payment confirmation activates prepaid plans on the selected date. Keep regular orders separate from subscription credits.
- Eligible on-time skips preserve a credit without extending validity. A cutoff must charge once. Attendance cannot charge again. Separate committed kitchen orders from forecasts.
- Catalog values match the reviewed Figma: Starter ₹1,350/15 credits/20 days, Standard ₹2,400/30/40, Extended ₹3,375/45/60. Checkout rejects overlaps. Razorpay orders preserve reserved dates until expiry and can be reconciled after an interrupted checkout. Counter payment requires admin confirmation. Service preferences, online refunds and live/payment webhook workflows remain pending.

## Next tasks

1. Review/merge Chunk 1 with teammate.
2. Review the verified Chunk 2 flow, confirm remaining business rules and publish the feature branch when authorized.
3. Build calendar, skips and credit ledger, then staff preparation and handover.
4. Complete menu, regular orders, notifications, profile and related admin controls.

Open decisions: exact meal timings, cancellation exceptions, delivery rules, payment workflows and inventory/report requirements. Original planning documents are missing locally. Password recovery, actual reminders, remaining-credit ledger and production CI/deployment are pending.

Update this page with each meaningful milestone, verified results and the next task. Use Git history for older handoffs.
