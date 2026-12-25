from datetime import timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import accounts, meals
from app.accounts import Customer
from app.main import app
from app.subscriptions import Subscription, local_today


def test_calendar_skips_ledger_and_authorization(db_engine, monkeypatch):
    monkeypatch.setattr(accounts, "_attempts", {})
    today = local_today()
    cutoff = meals.service_times(today)[1]
    clock = [cutoff - timedelta(hours=1)]
    monkeypatch.setattr(meals, "now_ist", lambda: clock[0])
    headers = {"X-MealNexus-Client": "web"}
    with TestClient(app, headers=headers) as buyer, TestClient(app, headers=headers) as outsider, TestClient(app, headers=headers) as admin:
        for index, client in enumerate((buyer, outsider, admin)):
            email = f"calendar-{index}@example.test"
            assert client.post("/api/auth/register", json={
                "full_name": f"Calendar Tester {index}", "email": email,
                "mobile": f"987654321{index}", "password": "calendar-fixture-password",
            }).status_code == 201
            assert client.post("/api/auth/signin", json={
                "identifier": email, "password": "calendar-fixture-password",
            }).status_code == 200
        with Session(db_engine) as db:
            db.execute(update(Customer).where(Customer.email == "calendar-2@example.test").values(is_admin=True))
            customer_id = db.scalar(select(Customer.id).where(Customer.email == "calendar-0@example.test"))
            subscription = Subscription(
                customer_id=customer_id, plan_name="Fixture plan", price_rupees=100,
                credits=2, starts_on=today, ends_on=today + timedelta(days=19),
                confirmed_at=(clock[0] - timedelta(days=1)).astimezone(timezone.utc),
            )
            db.add(subscription)
            db.commit()
            subscription_id = subscription.id

        def tick():
            with Session(db_engine) as db:
                meals.settle_and_schedule(db, db.get(Subscription, subscription_id), clock[0])
                db.commit()

        def calendar():
            response = buyer.get("/api/customer/calendar")
            assert response.status_code == 200
            return response.json()["subscriptions"][0]

        def skip(start, end=None, client=buyer):
            return client.post(f"/api/customer/calendar/{subscription_id}/skip", json={
                "starts_on": start.isoformat(), "ends_on": (end or start).isoformat(),
            })

        def undo(day, client=buyer):
            return client.post(f"/api/customer/calendar/{subscription_id}/skip/undo",
                               json={"service_date": day.isoformat()})

        tick()
        assert calendar()["remaining_credits"] == 2
        assert calendar()["days"][0]["status"] == "scheduled"
        assert buyer.get("/api/customer/dashboard").json()["next_meal"]["date"] == today.isoformat()
        assert outsider.get("/api/customer/calendar").json()["subscriptions"] == []
        assert skip(today, client=outsider).status_code == 404
        assert skip(today, client=admin).status_code == 403
        assert buyer.get("/api/admin/scheduling").status_code == 403
        assert skip(today, today + timedelta(days=20)).status_code == 422

        assert skip(today).json() == {"skipped": 1}
        tick()
        planned = calendar()["days"]
        assert planned[0]["can_undo_skip"] and planned[2]["status"] == "scheduled"
        assert undo(today, client=outsider).status_code == 404
        assert undo(today, client=admin).status_code == 403
        assert undo(today - timedelta(days=1)).status_code == 422
        assert undo(today).json() == {"restored": True}
        assert undo(today).json() == {"restored": False}
        restored = calendar()
        assert restored["remaining_credits"] == 2
        assert restored["days"][0]["status"] == "scheduled" and not restored["days"][0]["skip_requested_at"]
        assert restored["days"][2]["status"] == "available"
        assert buyer.get("/api/customer/dashboard").json()["next_meal"]["date"] == today.isoformat()
        later = today + timedelta(days=4)
        assert skip(later).json() == {"skipped": 1}
        assert undo(later).json() == {"restored": True}
        assert calendar()["days"][4]["status"] == "available"

        # Skips through the exact cutoff preserve credits, even beyond the rolling window.
        clock[0] = cutoff
        tick()
        assert skip(today).json()["skipped"] == 1
        assert skip(today).json()["skipped"] == 0
        assert undo(today).status_code == 409
        assert not calendar()["days"][0]["can_undo_skip"]
        assert skip(today + timedelta(days=8), today + timedelta(days=9)).json()["skipped"] == 2
        assert undo(today + timedelta(days=8)).json() == {"restored": True}
        days = calendar()["days"]
        assert days[8]["status"] == "available" and days[8]["booking_reference"] is None
        assert days[9]["status"] == "skipped" and days[9]["can_undo_skip"]
        notices = buyer.get("/api/customer/notifications").json()["notifications"]
        today_notices = [row["title"] for row in notices if row["kind"] == "skip" and f"{today:%d %b %Y}" in row["message"]]
        assert today_notices.count("On-time cancellation confirmed") == 2
        assert today_notices.count("Lunch skip undone") == 1
        clock[0] += timedelta(seconds=1)
        tick()
        assert calendar()["days"][0]["status"] == "skipped"
        assert calendar()["remaining_credits"] == 2
        tomorrow = today + timedelta(days=1)
        clock[0] = meals.service_times(tomorrow)[1] + timedelta(seconds=1)
        assert skip(tomorrow, tomorrow + timedelta(days=1)).status_code == 409
        assert calendar()["days"][2]["skip_requested_at"] is None
        tick()
        tick()
        assert calendar()["remaining_credits"] == 1
        assert calendar()["days"][1]["status"] == "charged"
        assert buyer.get("/api/customer/dashboard").json()["subscription"]["remaining_credits"] == 1
        review = admin.get("/api/admin/scheduling")
        assert review.status_code == 200
        charged = next(row for row in review.json()["bookings"] if row["status"] == "charged")
        reverse = f"/api/admin/scheduling/{charged['id']}/reverse"
        assert buyer.post(reverse, json={"reason": "test"}).status_code == 403
        assert admin.post(reverse, json={"reason": "test"}).status_code == 409
        assert admin.post(reverse, json={"reason": "   "}).status_code == 422

        # Synthetic historical inconsistency: a proven on-time skip with a debit.
        with Session(db_engine) as db:
            booking = db.get(meals.MealBooking, charged["id"])
            booking.skip_requested_at = (meals.service_times(tomorrow)[1] - timedelta(minutes=1)).astimezone(timezone.utc)
            db.commit()
        assert admin.post(reverse, json={"reason": "Verified fixture debit error"}).status_code == 200
        assert admin.post(reverse, json={"reason": "Duplicate retry"}).status_code == 200
        result = calendar()
        assert result["remaining_credits"] == 2
        assert result["days"][1]["status"] == "reversed"
        assert "Verified fixture debit error" not in buyer.get("/api/customer/calendar").text
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(meals.CreditEntry)) == 2

        clock[0] = meals.service_times(today + timedelta(days=3))[1] + timedelta(seconds=1)
        tick()
        tick()
        clock[0] = meals.service_times(today + timedelta(days=6))[1] + timedelta(seconds=1)
        tick()
        assert 0 <= calendar()["remaining_credits"] <= 2
        assert calendar()["ends_on"] == (today + timedelta(days=19)).isoformat()


def test_scheduler_does_not_invent_historical_debits(db_engine):
    today = local_today()
    now = meals.service_times(today)[1] + timedelta(minutes=1)
    with Session(db_engine) as db:
        customer = Customer(full_name="Fixture", email="historical@example.test", password_hash="fixture")
        db.add(customer)
        db.flush()
        subscription = Subscription(customer_id=customer.id, plan_name="Fixture", price_rupees=100,
                                    credits=2, starts_on=today - timedelta(days=5),
                                    ends_on=today + timedelta(days=10),
                                    confirmed_at=(now - timedelta(days=6)).astimezone(timezone.utc))
        db.add(subscription)
        db.flush()
        meals.settle_and_schedule(db, subscription, now)
        db.commit()
        assert meals.remaining_credits(db, subscription) == 2
        assert min(meals.booking_entries(db, subscription.id)) > today
