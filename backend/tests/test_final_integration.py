from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import accounts, admin, email_notifications, food, meals, notifications, self_service, staff, subscriptions
from app.accounts import COOKIE, Customer, token_digest
from app.main import app
from app.self_service import PasswordReset

HEADERS = {"X-MealNexus-Client": "web"}
PASSWORD = "synthetic-test-password"


def register(client, index):
    data = {"full_name": f"Fixture User {index}", "email": f"fixture-{index}@example.test",
            "mobile": f"987654321{index}", "password": PASSWORD}
    assert client.post("/api/auth/register", json=data).status_code == 201
    assert client.post("/api/auth/signin", json={"identifier": data["email"], "password": PASSWORD}).status_code == 200
    return data


def test_profile_and_password_recovery(db_engine, monkeypatch):
    monkeypatch.setattr(accounts, "_attempts", {})
    monkeypatch.setattr(accounts, "_window_end", 0.0)
    captured = []
    with TestClient(app, headers=HEADERS) as customer, TestClient(app, headers=HEADERS) as other:
        first = register(customer, 0)
        second = register(other, 1)
        profile = customer.get("/api/customer/profile").json()["customer"]
        assert profile["delivery_address"] is None
        assert "password_hash" not in profile
        edited = {"full_name": "Updated Fixture", "email": first["email"], "mobile": first["mobile"],
                  "delivery_address": "Synthetic Address", "delivery_locality": "Fixture Locality",
                  "delivery_pincode": "411038", "current_password": PASSWORD}
        assert customer.post("/api/customer/profile", json=dict(edited, delivery_pincode="123")).status_code == 422
        assert customer.post("/api/customer/profile", json=dict(edited, current_password="bad")).status_code == 400
        assert customer.post("/api/customer/profile", json=dict(edited, email=second["email"])).status_code == 409
        assert customer.post("/api/customer/profile", json=dict(edited, id=profile["id"])).status_code == 422
        assert customer.post("/api/customer/profile", json=edited, headers={"Origin":"https://untrusted.invalid"}).status_code == 403
        response = customer.post("/api/customer/profile", json=edited)
        assert response.status_code == 200 and response.json()["customer"]["delivery_pincode"] == "411038"
        assert other.get("/api/customer/profile").json()["customer"]["full_name"] == second["full_name"]
        previous = customer.cookies.get(COOKIE)
        new_password = "  new-fixture-password  "
        assert customer.post("/api/auth/password", json={"current_password": PASSWORD,
                             "new_password": new_password}).status_code == 200
        assert customer.get("/api/auth/session", headers={"Cookie":f"{COOKIE}={previous}"}).status_code == 401
        assert customer.post("/api/auth/signin", json={"identifier": first["email"], "password": new_password}).status_code == 200
        previous = customer.cookies.get(COOKIE)

        monkeypatch.setattr(self_service, "recovery_available", lambda: False)
        assert customer.post("/api/auth/forgot-password", json={"identifier":first["email"]}).status_code == 503
        monkeypatch.setattr(self_service, "recovery_available", lambda: True)
        monkeypatch.setattr(self_service, "deliver_reset", lambda email, token: captured.append((email, token)))
        assert customer.post("/api/auth/forgot-password", json={"identifier":first["mobile"]}).status_code == 422
        assert captured == []
        unknown = customer.post("/api/auth/forgot-password", json={"identifier":"missing@example.test"})
        known = customer.post("/api/auth/forgot-password", json={"identifier":first["email"].upper()})
        assert unknown.status_code == known.status_code == 200 and unknown.json() == known.json()
        assert len(captured) == 1 and captured[0][0] == first["email"]
        token = captured[0][1]
        assert token not in known.text
        with Session(db_engine) as db:
            row = db.get(PasswordReset, token_digest(token))
            assert row and db.get(PasswordReset, token) is None
        assert customer.post("/api/auth/forgot-password", json={"identifier":first["email"]}).status_code == 200
        assert len(captured) == 1
        reset = {"token":token, "new_password":"recovered-fixture-password"}
        assert customer.post("/api/auth/reset-password", json=reset).status_code == 200
        assert customer.post("/api/auth/reset-password", json=reset).status_code == 400
        assert customer.get("/api/auth/session", headers={"Cookie":f"{COOKIE}={previous}"}).status_code == 401
        assert customer.post("/api/auth/signin", json={"identifier":first["email"],"password":reset["new_password"]}).status_code == 200

        assert customer.post("/api/auth/forgot-password", json={"identifier":first["email"]}).status_code == 200
        expired = captured[-1][1]
        with Session(db_engine) as db:
            row = db.get(PasswordReset, token_digest(expired))
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        assert customer.post("/api/auth/reset-password", json=dict(reset, token=expired)).status_code == 400


def test_connected_system_workflow(db_engine, monkeypatch):
    """One paid customer journey through the admin, kitchen, notification, and reporting APIs."""
    monkeypatch.setattr(accounts, "_attempts", {})
    monkeypatch.setattr(accounts, "_window_end", 0.0)
    today = subscriptions.local_today()
    service_day = today + timedelta(days=1)
    monkeypatch.setattr(meals, "engine", db_engine)
    cutoff = meals.service_times(service_day)[1]
    clock = [cutoff - timedelta(minutes=40)]
    for module in (meals, staff, food, notifications):
        monkeypatch.setattr(module, "now_ist", lambda: clock[0])
    with TestClient(app, headers=HEADERS) as buyer, TestClient(app, headers=HEADERS) as manager, \
         TestClient(app, headers=HEADERS) as worker, TestClient(app, headers=HEADERS) as outsider:
        buyer_data = register(buyer, 0)
        admin_data = register(manager, 1)
        register(outsider, 3)
        with Session(db_engine) as db:
            opted_in = datetime.now(timezone.utc)
            db.execute(update(Customer).where(Customer.email == buyer_data["email"]).values(
                email_verified_at=opted_in, email_notifications_since=opted_in))
            db.execute(update(Customer).where(Customer.email == admin_data["email"]).values(is_admin=True))
            db.commit()
        worker_data = {"full_name":"Staff Fixture", "email":"worker@example.test", "mobile":"9876543212", "password":PASSWORD}
        assert manager.post("/api/admin/staff", json=worker_data).status_code == 201
        assert worker.post("/api/auth/signin", json={"identifier":worker_data["email"],"password":PASSWORD}).json()["role"] == "staff"
        assert worker.get("/api/customer/profile").status_code == 403
        assert buyer.get("/api/admin/overview").status_code == 403
        assert outsider.get("/api/customer/notifications").json()["notifications"] == []

        plan = buyer.get("/api/customer/plans").json()["plans"]["starter"]
        order = buyer.post("/api/customer/subscriptions", json={"plan":"starter","starts_on":str(service_day),
                           "expected_version":plan["version"]})
        assert order.status_code == 201
        confirmed = manager.post(f"/api/admin/counter-payments/{order.json()['id']}/confirm")
        assert confirmed.status_code == 200
        sub_id = confirmed.json()["id"]
        with Session(db_engine) as db:
            queued = db.scalar(select(notifications.Notification).join(email_notifications.NotificationEmail)
                               .where(notifications.Notification.event_key == f"sub:{sub_id}:confirmed"))
            assert queued is not None
        for module in (subscriptions, food, admin):
            monkeypatch.setattr(module, "local_today", lambda: service_day)
        # The committed subscription is materialized prospectively before its cutoff.
        meals.scheduler_tick()
        assert buyer.get("/api/customer/dashboard").json()["subscription"]["remaining_credits"] == 15
        first = buyer.get("/api/customer/notifications").json()
        assert any(item["kind"] == "reminder" for item in first["notifications"])
        assert buyer.post("/api/customer/notifications/read",json={"through_id":first["through_id"]}).status_code == 200
        assert buyer.get("/api/customer/notifications").json()["unread"] == 0
        skip_day = service_day+timedelta(days=1)
        assert buyer.post(f"/api/customer/calendar/{sub_id}/skip",json={"starts_on":str(skip_day),"ends_on":str(skip_day)}).json()["skipped"] == 1
        clock[0] = cutoff+timedelta(seconds=1)
        meals.scheduler_tick()
        meals.scheduler_tick()
        dashboard = buyer.get("/api/customer/dashboard").json()
        assert dashboard["subscription"]["remaining_credits"] == 14
        item=manager.post("/api/admin/menu/items",json={"name":"Fixture Thali","description":"Synthetic dish","category":"Thali",
                           "price_rupees":100,"subscription_lunch":True}).json()
        assert manager.post("/api/admin/menu/publish",json={"service_date":str(service_day),"item_ids":[item["id"]]}).status_code == 200
        assert manager.post("/api/admin/menu/publish", json={"service_date": str(service_day),
                            "menu_type": "subscription", "item_ids": [item["id"]]}).status_code == 200
        assert buyer.get("/api/customer/menu").json()["published"]
        regular = buyer.post("/api/customer/orders", json={"request_id":str(uuid4()),"service_date":str(service_day),
                             "lines":[{"food_item_id":item["id"],"quantity":1}],"expected_total_rupees":100,
                             "fulfillment":"takeaway","payment_method":"counter"})
        assert regular.status_code == 201
        regular_id = regular.json()["id"]
        assert len(worker.get("/api/staff/queue").json()["orders"]) == 1
        assert manager.post(f"/api/admin/food-orders/{regular_id}/confirm").status_code == 200
        queue = worker.get("/api/staff/queue").json()["orders"]
        assert len(queue) == 2
        booking = next(row for row in queue if row["kind"] == "booking")
        assert manager.get("/api/admin/overview").json()["pending_kitchen"] == 2
        order_path = f"/api/staff/kitchen/order/{regular_id}"
        bulk_path = "/api/staff/kitchen/ready"
        bulk_body = {"service_date": str(service_day)}
        def mark_ready(path, body):
            with TestClient(app, headers=HEADERS, cookies={COOKIE: worker.cookies.get(COOKIE)}) as client:
                return client.post(path, json=body)
        if db_engine.dialect.name == "postgresql":
            with ThreadPoolExecutor(max_workers=2) as executor:
                bulk_result = executor.submit(mark_ready, bulk_path, bulk_body)
                order_result = executor.submit(mark_ready, order_path, {"status": "ready"})
                bulk_reply, order_reply = bulk_result.result(), order_result.result()
        else:
            order_reply = mark_ready(order_path, {"status": "ready"})
            bulk_reply = mark_ready(bulk_path, bulk_body)
        assert order_reply.status_code == 200 and order_reply.json()["prepared"]
        assert bulk_reply.status_code == 200 and bulk_reply.json()["marked_ready"] in (1, 2)
        assert worker.post(bulk_path, json=bulk_body).json() == {"marked_ready": 0}
        assert manager.get("/api/admin/overview").json()["pending_kitchen"] == 0
        attendance={"customer":buyer_data["full_name"],"booking_code":booking["reference"],"service_date":str(service_day)}
        assert worker.post("/api/staff/attendance/verify",json=attendance).json()["result"] == "verified"
        assert worker.post("/api/staff/attendance/verify",json=attendance).json()["result"] == "already_verified"
        history=buyer.get("/api/customer/history").json()
        pickup=next(row for row in history["orders"] if row["id"] == regular_id)["pickup_code"]
        assert worker.post(f"/api/staff/handover/order/{regular_id}",json={"action":"pickup","pickup_code":pickup}).status_code == 200
        assert buyer.get("/api/customer/dashboard").json()["subscription"]["remaining_credits"] == 14
        ready_keys = {f"booking:{booking['id']}:kitchen:ready", f"order:{regular_id}:kitchen:ready"}
        in_app_only = ready_keys | {f"booking:{booking['id']}:attendance", f"order:{regular_id}:kitchen:picked_up"}
        legacy_event = f"booking:{booking['id']}:kitchen:preparing"
        sent = []
        monkeypatch.setattr(email_notifications.mail_transport, "send",
                            lambda recipient, subject, body, **kwargs: sent.append((recipient, subject, body)))
        with Session(db_engine) as db:
            queued = list(db.scalars(select(notifications.Notification).join(email_notifications.NotificationEmail)))
            assert {"reminder", "skip", "plan", "credit", "order"} <= {notice.kind for notice in queued}
            queued_keys = {notice.event_key for notice in queued}
            assert f"order:{regular_id}:confirmed" in queued_keys
            assert not queued_keys & in_app_only
            reminder = next(notice for notice in queued if notice.kind == "reminder")
            email_notifications.deliver_notification(db, reminder.id, clock[0])
            assert db.get(email_notifications.NotificationEmail, reminder.id).status == "cancelled"
            ready = list(db.scalars(select(notifications.Notification)
                                   .where(notifications.Notification.event_key.in_(ready_keys))))
            assert {notice.event_key for notice in ready} == ready_keys and len(ready) == 2
            assert any("ready for pickup" in notice.message for notice in ready)
            customer_id = db.scalar(select(Customer.id).where(Customer.email == buyer_data["email"]))
            now = datetime.now(timezone.utc)
            notifications.emit(db, customer_id, legacy_event, "order", "Old kitchen update", "Preparing.", now)
            for notice in ready:
                db.add(email_notifications.NotificationEmail(notification_id=notice.id, recipient=buyer_data["email"],
                                                            next_attempt_at=now))
            db.commit()
            legacy_id = db.scalar(select(notifications.Notification.id).where(notifications.Notification.event_key == legacy_event))
            delivery_time = datetime.now(timezone.utc) + timedelta(seconds=1)
            for notice_id in (legacy_id, *(notice.id for notice in ready)):
                email_notifications.deliver_notification(db, notice_id, delivery_time)
                assert db.get(email_notifications.NotificationEmail, notice_id).status == "cancelled"
            assert not sent
            payment = next(notice for notice in queued if notice.event_key == f"order:{regular_id}:confirmed")
            email_notifications.deliver_notification(db, payment.id, delivery_time)
            assert db.get(email_notifications.NotificationEmail, payment.id).status == "sent"
            assert len(sent) == 1 and sent[0][0] == buyer_data["email"]
            assert "Regular order payment confirmed" in sent[0][2]
        inbox=buyer.get("/api/customer/notifications").json()
        assert inbox["unread"] > 0
        with Session(db_engine) as db:
            assert in_app_only <= set(db.scalars(select(notifications.Notification.event_key)))
        assert {"reminder","skip","plan","credit","order"} <= {row["kind"] for row in inbox["notifications"]}
        assert len(inbox["notifications"]) == len({row["id"] for row in inbox["notifications"]})
        assert len(buyer.get("/api/customer/notifications").json()["notifications"]) == len(inbox["notifications"])
        assert outsider.get("/api/customer/notifications").json()["notifications"] == []
        assert outsider.post("/api/customer/notifications/read",json={"through_id":inbox["through_id"]}).status_code == 200
        assert buyer.get("/api/customer/notifications").json()["unread"] == inbox["unread"]
        assert manager.get("/api/admin/reports",params={"month":str(today)}).json()["total_revenue"] == 1450
        report=manager.get("/api/admin/reports",params={"month":str(service_day)}).json()
        assert report["charged"] == report["attended"] == 1
        assert manager.get("/api/admin/overview").json()["pending_kitchen"] == 0


def test_notification_thresholds(db_engine, monkeypatch):
    monkeypatch.setattr(accounts, "_attempts", {})
    today = subscriptions.local_today()
    clock = [datetime.combine(today, datetime.min.time(), meals.IST)]
    monkeypatch.setattr(notifications, "now_ist", lambda: clock[0])
    with TestClient(app, headers=HEADERS) as customer:
        data = register(customer, 0)
        with Session(db_engine) as db:
            account = db.scalar(select(Customer).where(Customer.email == data["email"]))
            sub = subscriptions.Subscription(customer_id=account.id, plan_name="Fixture Plan", price_rupees=100,
                                             credits=3, starts_on=today, ends_on=today+timedelta(days=5),
                                             confirmed_at=(clock[0]-timedelta(days=1)).astimezone(timezone.utc))
            db.add(sub)
            db.commit()
            sub_id=sub.id
        first = customer.get("/api/customer/notifications").json()
        assert any("3 lunch credits remaining" in row["message"] for row in first["notifications"])
        assert sum(row["title"] == "Plan expiry reminder" for row in first["notifications"]) == 1
        clock[0] += timedelta(days=5)
        for index in range(3):
            with Session(db_engine) as db:
                booking = meals.make_booking(sub_id, today + timedelta(days=index))
                db.add(booking)
                db.flush()
                db.add(meals.CreditEntry(booking_id=booking.id, delta=-1, created_at=clock[0].astimezone(timezone.utc)))
                db.commit()
            latest=customer.get("/api/customer/notifications").json()
        assert any("1 lunch credits remaining" in row["message"] for row in latest["notifications"])
        assert any(row["title"]=="Meal credits exhausted" for row in latest["notifications"])
        assert sum(row["title"]=="Plan expiry reminder" for row in latest["notifications"]) == 2
        assert customer.get("/api/customer/notifications").json() == latest
