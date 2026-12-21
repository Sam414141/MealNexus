from datetime import datetime, time, timedelta
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import meals, staff, subscriptions
from app.accounts import Customer
from app.meals import CreditEntry, MealBooking, MealServiceOverride
from app.subscriptions import Subscription, local_today
from app.timings import IST
from test_admin_controls import admin_fixture, client
from test_customer_accounts import db_engine


def test_service_preference_workflow(db_engine, monkeypatch):
    _, customer_id, _ = admin_fixture(db_engine)
    today = local_today()
    first_day = today + timedelta(days=1)
    second_day = first_day + timedelta(days=1)
    skipped_day = first_day + timedelta(days=2)
    far_day = first_day + timedelta(days=8)
    clock = [datetime.combine(today, time(9), IST)]
    monkeypatch.setattr(meals, "now_ist", lambda: clock[0])
    monkeypatch.setattr(staff, "now_ist", lambda: clock[0])
    monkeypatch.setattr(subscriptions, "local_today", lambda: clock[0].date())
    monkeypatch.setattr(meals, "engine", db_engine)
    code_path = "/api/admin/delivery-pincodes"
    checkout_path = "/api/customer/subscriptions"
    payload = {"plan": "starter", "starts_on": str(first_day), "service_mode": "tiffin"}
    pin = {"pincode": "411038", "enabled": True}
    with client("customer") as buyer, client("admin") as manager, client("staff") as worker:
        assert buyer.get(code_path).status_code == 403
        assert worker.post(code_path, json=pin).status_code == 403
        assert manager.post(code_path, json=dict(pin, pincode="123")).status_code == 422
        assert manager.post(code_path, json=pin, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
        assert not buyer.get("/api/customer/plans").json()["delivery"]["eligible"]
        assert buyer.post(checkout_path, json=payload).status_code == 409
        with Session(db_engine) as db:
            row = db.get(Customer, customer_id)
            row.delivery_address, row.delivery_locality, row.delivery_pincode = "Fixture Flat", "Fixture Area", "411038"
            db.commit()
        assert buyer.post(checkout_path, json=payload).status_code == 409
        assert manager.post(code_path, json=pin).status_code == 200
        assert buyer.get("/api/customer/plans").json()["delivery"]["eligible"]
        request = buyer.post(checkout_path, json=payload).json()
        assert request["price_rupees"] == 1350 and request["default_service_mode"] == "tiffin"
        snapshot = request["default_delivery_address"]
        assert snapshot == "Fixture Flat, Fixture Area - 411038"
        assert buyer.post(checkout_path, json=payload).json()["id"] == request["id"]
        alternate = buyer.post(checkout_path, json=dict(payload, service_mode="takeaway")).json()
        assert alternate["id"] != request["id"]
        confirm = f"/api/admin/counter-payments/{request['id']}/confirm"
        assert manager.post(code_path, json=dict(pin, enabled=False)).status_code == 200
        assert manager.post(confirm).status_code == 409
        assert manager.post(code_path, json=pin).status_code == 200
        with Session(db_engine) as db:
            db.get(Customer, customer_id).delivery_address = "New Fixture Flat"
            db.commit()
        result = manager.post(confirm).json()
        assert result["default_delivery_address"] == snapshot
        sub_id = result["id"]
        assert manager.post(confirm).json()["id"] == sub_id
        preference = f"/api/customer/calendar/{sub_id}/service"
        def change(day, mode, session=buyer):
            return session.post(preference, json={"service_date": str(day), "service_mode": mode})
        def calendar_day(day):
            calendar = buyer.get("/api/customer/calendar").json()
            return next(row for row in calendar["subscriptions"][0]["days"] if row["date"] == str(day))
        assert change(first_day, "takeaway", worker).status_code == 403
        assert change(today, "takeaway").status_code == 422
        assert change(first_day, "delivery").status_code == 422
        assert change(far_day, "dine_in").status_code == 200
        assert calendar_day(far_day)["service_mode"] == "dine_in" and calendar_day(far_day)["booking_reference"] is None
        meals.scheduler_tick()
        assert calendar_day(first_day)["delivery_address"] == snapshot
        assert change(second_day, "takeaway").status_code == 200
        if db_engine.dialect.name == "postgresql":
            def concurrent_change(mode):
                with client("customer") as other:
                    return change(second_day, mode, other).status_code
            with ThreadPoolExecutor(max_workers=2) as pool:
                assert list(pool.map(concurrent_change, ("dine_in", "takeaway"))) == [200, 200]
            assert change(second_day, "takeaway").status_code == 200
            with Session(db_engine) as db:
                assert db.scalar(select(func.count()).select_from(MealServiceOverride).where(
                    MealServiceOverride.subscription_id == sub_id, MealServiceOverride.service_date == second_day)) == 1
        changed_address = change(first_day, "tiffin").json()["delivery_address"]
        assert changed_address.startswith("New Fixture Flat")
        assert manager.post(code_path, json=dict(pin, enabled=False)).status_code == 200
        assert change(second_day, "tiffin").status_code == 409
        assert calendar_day(first_day)["delivery_address"] == changed_address
        assert buyer.post(f"/api/customer/calendar/{sub_id}/skip", json={"starts_on": str(skipped_day), "ends_on": str(skipped_day)}).status_code == 200
        assert change(skipped_day, "dine_in").status_code == 409
        # The scheduler continues honoring previously confirmed delivery selections, including after PIN deactivation.
        clock[0] = datetime.combine(first_day, time(11, 1), IST)
        meals.scheduler_tick()
        meals.scheduler_tick()
        assert change(first_day, "takeaway").status_code == 409
        queue = worker.get("/api/staff/queue").json()["orders"]
        tiffin = queue[0]
        assert tiffin["service_mode"] == "tiffin" and tiffin["delivery_address"] == changed_address
        assert buyer.post(f"/api/customer/attendance/{tiffin['id']}/qr").status_code == 409
        for status in ("preparing", "ready"):
            assert worker.post(f"/api/staff/kitchen/booking/{tiffin['id']}", json={"status": status}).status_code == 200
        for action, expected in (("dispatch", "dispatched"), ("deliver", "delivered")):
            assert worker.post(f"/api/staff/handover/booking/{tiffin['id']}", json={"action": action}).json()["handover_status"] == expected
        assert buyer.get("/api/customer/dashboard").json()["today_meal"]["handover_status"] == "delivered"
        clock[0] = datetime.combine(second_day, time(11, 1), IST)
        meals.scheduler_tick()
        takeaway = worker.get("/api/staff/queue").json()["orders"][0]
        assert takeaway["service_mode"] == "takeaway" and takeaway["delivery_address"] is None
        for status in ("preparing", "ready"):
            assert worker.post(f"/api/staff/kitchen/booking/{takeaway['id']}", json={"status": status}).status_code == 200
        pickup = calendar_day(second_day)["pickup_code"]
        assert worker.post(f"/api/staff/handover/booking/{takeaway['id']}", json={"action": "pickup", "pickup_code": pickup}).json()["handover_status"] == "picked_up"
        clock[0] = datetime.combine(skipped_day, time(11, 1), IST)
        meals.scheduler_tick()
        assert calendar_day(far_day)["booking_reference"] and calendar_day(far_day)["service_mode"] == "dine_in"
        assert calendar_day(skipped_day)["status"] == "skipped"
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(CreditEntry)) == 2
            assert meals.remaining_credits(db, db.get(Subscription, sub_id)) == 13
            default_day = db.scalar(select(MealBooking).where(MealBooking.subscription_id == sub_id,
                                                              MealBooking.service_date == first_day+timedelta(days=7)))
            assert default_day.service_mode == "tiffin" and default_day.delivery_address == snapshot


def test_tiffin_test_payment_amount(db_engine, monkeypatch):
    from app import razorpay_gateway as gateway
    _, customer_id, _ = admin_fixture(db_engine)
    with Session(db_engine) as db:
        row = db.get(Customer, customer_id)
        row.delivery_address, row.delivery_locality, row.delivery_pincode = "Fixture Flat", "Fixture Area", "411038"
        db.commit()
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_ID", "rzp_test_fixture")
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_SECRET", "fixture-secret")
    calls = []
    def provider(path, payload=None):
        calls.append((path, payload))
        if path == "orders":
            return {"id": "order_delivery", "amount": payload["amount"], "currency": "INR", "status": "created"}
        return {"id": "pay_delivery", "order_id": "order_delivery", "amount": 135000, "currency": "INR",
                "status": "captured", "captured": True, "amount_refunded": 0}
    monkeypatch.setattr(gateway, "request", provider)
    import hashlib
    import hmac
    with client("customer") as buyer, client("admin") as manager:
        assert manager.post("/api/admin/delivery-pincodes", json={"pincode": "411038", "enabled": True}).status_code == 200
        result = buyer.post("/api/customer/subscriptions", json={"plan": "starter", "starts_on": str(local_today()),
            "payment_method": "razorpay", "service_mode": "tiffin"}).json()
        assert calls[0][1]["amount"] == result["checkout"]["amount"] == 135000
        signature = hmac.new(b"fixture-secret", b"order_delivery|pay_delivery", hashlib.sha256).hexdigest()
        confirmed = buyer.post(f"/api/customer/subscriptions/{result['id']}/verify-payment", json={
            "razorpay_order_id": "order_delivery", "razorpay_payment_id": "pay_delivery", "razorpay_signature": signature})
        assert confirmed.status_code == 200 and confirmed.json()["default_service_mode"] == "tiffin"
        assert confirmed.json()["price_rupees"] == 1350
