from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import admin, meals
from app.meals import CreditEntry, MealBooking, aware, make_booking
from app.notifications import Notification
from app.subscriptions import Subscription, local_today
from test_admin_controls import admin_fixture, client
from test_customer_accounts import db_engine


def test_finalized_timing_workflow(db_engine, monkeypatch):
    _, customer_id, _ = admin_fixture(db_engine)
    today = local_today()
    clock = [datetime.combine(today, time(8), meals.IST)]
    monkeypatch.setattr(admin, "now_ist", lambda: clock[0])
    monkeypatch.setattr(meals, "now_ist", lambda: clock[0])
    monkeypatch.setattr(meals, "engine", db_engine)
    first_day = today + timedelta(days=1)
    second_day = today + timedelta(days=2)
    third_day = today + timedelta(days=3)
    fourth_day = today + timedelta(days=4)

    with Session(db_engine) as db:
        subscription = Subscription(customer_id=customer_id, plan_name="Fixture Plan", price_rupees=600,
                                    credits=6, starts_on=first_day, ends_on=today + timedelta(days=8),
                                    confirmed_at=clock[0].astimezone(timezone.utc))
        db.add(subscription)
        db.flush()
        subscription_id = subscription.id
        for day in (first_day, second_day, fourth_day):
            db.add(make_booking(subscription_id, day))
        db.commit()

    with client("admin") as manager, client("customer") as buyer, client("staff") as worker:
        current = manager.get("/api/admin/timings").json()
        assert (current["active_start"], current["active_end"], current["cutoff"]) == ("13:00", "15:00", "11:00")
        assert current["cutoff_hours"] == 2
        path = f"/api/customer/calendar/{subscription_id}/skip"
        assert buyer.post(path, json={"starts_on": str(third_day), "ends_on": str(third_day)}).status_code == 200
        later = {"starts_at": "14:00", "ends_at": "16:00", "effective_on": str(fourth_day)}
        earlier = {"starts_at": "12:30", "ends_at": "14:30", "effective_on": str(first_day)}
        assert buyer.post("/api/admin/timings", json=earlier).status_code == 403
        assert worker.post("/api/admin/timings", json=earlier).status_code == 403
        assert manager.post("/api/admin/timings", json=dict(earlier, effective_on=str(today))).status_code == 422
        assert manager.post("/api/admin/timings", json=dict(earlier, starts_at="01:00")).status_code == 422
        assert manager.post("/api/admin/timings", json=later).status_code == 200

        if db_engine.dialect.name == "postgresql":
            def save():
                with client("admin") as other:
                    return other.post("/api/admin/timings", json=earlier).status_code
            with ThreadPoolExecutor(max_workers=2) as pool:
                scheduled = pool.submit(save)
                worker_tick = pool.submit(meals.scheduler_tick)
                assert scheduled.result(timeout=15) == 200
                worker_tick.result(timeout=15)
        else:
            assert manager.post("/api/admin/timings", json=earlier).status_code == 200
            meals.scheduler_tick()

        def calendar():
            return next(row for row in buyer.get("/api/customer/calendar").json()["subscriptions"] if row["id"] == subscription_id)

        def at(value):
            return datetime.fromisoformat(value).astimezone(meals.IST).strftime("%H:%M")

        days = {day["date"]: day for day in calendar()["days"]}
        for day in (first_day, second_day, third_day):
            row = days[str(day)]
            assert (at(row["service_at"]), at(row["service_end_at"]), at(row["cutoff_at"])) == ("12:30", "14:30", "10:30")
        row = days[str(fourth_day)]
        assert (at(row["service_at"]), at(row["service_end_at"]), at(row["cutoff_at"])) == ("14:00", "16:00", "12:00")
        assert days[str(third_day)]["status"] == "skipped"

        # Exactly at the cutoff is eligible; later requests cannot erase a debit.
        clock[0] = datetime.combine(first_day, time(10, 30), meals.IST)
        assert buyer.post(path, json={"starts_on": str(first_day), "ends_on": str(first_day)}).status_code == 200
        clock[0] = datetime.combine(second_day, time(9, 30), meals.IST)
        meals.scheduler_tick()
        with Session(db_engine) as db:
            booking = db.scalar(select(MealBooking).where(MealBooking.subscription_id == subscription_id,
                                                           MealBooking.service_date == second_day))
            reminder = db.scalar(select(Notification).where(Notification.event_key == f"booking:{booking.id}:reminder"))
            assert reminder and "10:30 IST" in reminder.message
            assert aware(booking.cutoff_at).astimezone(meals.IST).time() == time(10, 30)
        clock[0] += timedelta(hours=1, seconds=1)
        assert buyer.post(path, json={"starts_on": str(second_day), "ends_on": str(second_day)}).status_code == 409
        meals.scheduler_tick()
        meals.scheduler_tick()
        result = calendar()
        assert result["remaining_credits"] == 5
        assert result["days"][0]["status"] == "skipped"
        assert result["days"][1]["status"] == "charged"
        assert result["days"][2]["status"] == "skipped"
        assert manager.get("/api/admin/timings").json()["cutoff"] == "10:30"
        with Session(db_engine) as db:
            debits = list(db.scalars(select(CreditEntry).join(MealBooking).where(MealBooking.subscription_id == subscription_id)))
            assert len(debits) == 1 and debits[0].delta == -1
