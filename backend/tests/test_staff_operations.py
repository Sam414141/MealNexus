from datetime import timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import accounts, staff
from app.accounts import Customer
from app.food import FoodItem, RegularOrder, RegularOrderLine
from app.main import app
from app.meals import CreditEntry, make_booking, remaining_credits, service_times
from app.staff import KitchenTask, MealAttendance
from app.subscriptions import Subscription, local_today


def test_staff_workflow(db_engine, monkeypatch):
    monkeypatch.setattr(accounts, "_attempts", {})
    today = local_today()
    cutoff = service_times(today)[1]
    now = cutoff + timedelta(minutes=1)
    monkeypatch.setattr(staff, "now_ist", lambda: now)
    headers = {"X-MealNexus-Client": "web"}
    buyer_data = {"full_name": "Dining Fixture", "email": "dining@example.test", "mobile": "9876543210",
                  "password": "dining-fixture-password"}
    admin_data = dict(buyer_data, full_name="Admin Fixture", email="staff-admin@example.test", mobile="9876543211")
    staff_data = dict(buyer_data, full_name="Staff Fixture", email="staff-fixture@example.test", mobile="9876543212")

    with TestClient(app, headers=headers) as buyer, TestClient(app, headers=headers) as admin, TestClient(app, headers=headers) as worker:
        for client, data in ((buyer, buyer_data), (admin, admin_data)):
            assert client.post("/api/auth/register", json=data).status_code == 201
            assert client.post("/api/auth/signin", json={"identifier": data["email"], "password": data["password"]}).status_code == 200
        with Session(db_engine) as db:
            db.execute(update(Customer).where(Customer.email == admin_data["email"]).values(is_admin=True))
            db.commit()
        assert buyer.post("/api/auth/register", json=dict(staff_data, is_staff=True)).status_code == 422
        assert buyer.post("/api/admin/staff", json=staff_data).status_code == 403
        created = admin.post("/api/admin/staff", json=staff_data)
        assert created.status_code == 201 and "password" not in created.text
        assert worker.post("/api/auth/signin", json={"identifier": staff_data["email"],
                           "password": staff_data["password"]}).json()["role"] == "staff"
        assert worker.get("/api/auth/session").json() == {"role": "staff"}
        assert worker.get("/api/customer/dashboard").status_code == 403
        assert worker.get("/api/customer/plans").status_code == 403
        assert worker.get("/api/customer/menu").status_code == 403
        assert worker.get("/api/admin/dashboard").status_code == 403
        assert buyer.get("/api/staff/queue").status_code == 403
        assert admin.get("/api/staff/queue").status_code == 403

        with Session(db_engine) as db:
            buyer_id = db.scalar(select(Customer.id).where(Customer.email == buyer_data["email"]))
            bookings = {}
            subscription_id = None
            for index, (name, mode, charged, skip) in enumerate((
                ("Dining", "dine_in", True, False),
                ("Skipped", "dine_in", False, True),
                ("Uncharged", "dine_in", False, False),
                ("Delivery", "tiffin", True, False),
                ("Problem", "tiffin", True, False),
            )):
                if index == 0:
                    customer_id = buyer_id
                else:
                    other = Customer(full_name=name + " Fixture", email=f"{name.lower()}@example.test", password_hash="fixture")
                    db.add(other)
                    db.flush()
                    customer_id = other.id
                subscription = Subscription(customer_id=customer_id, plan_name="Fixture", price_rupees=100,
                                            credits=1, starts_on=today, ends_on=today + timedelta(days=3),
                                            confirmed_at=(cutoff - timedelta(days=1)).astimezone(timezone.utc))
                db.add(subscription)
                db.flush()
                booking = make_booking(subscription.id, today)
                booking.service_mode = mode
                if mode == "tiffin":
                    booking.delivery_address = "Synthetic fixture address"
                if skip:
                    booking.skip_requested_at = (cutoff - timedelta(minutes=1)).astimezone(timezone.utc)
                db.add(booking)
                db.flush()
                bookings[name] = booking.id
                if charged:
                    db.add(CreditEntry(booking_id=booking.id, delta=-1, created_at=now.astimezone(timezone.utc)))
                if name == "Dining":
                    subscription_id = subscription.id
                if name == "Uncharged":
                    db.add(make_booking(subscription.id, today + timedelta(days=1)))
            food = FoodItem(name="Takeaway Fixture", description="", category="Thali", price_rupees=95, subscription_lunch=False)
            db.add(food)
            db.flush()
            order_ids = []
            for paid in (True, False):
                order = RegularOrder(customer_id=buyer_id, request_id=str(uuid4()), service_date=today,
                                     created_at=now.astimezone(timezone.utc), fulfillment="takeaway",
                                     instructions="", total_rupees=95, payment_method="counter",
                                     confirmed_at=now.astimezone(timezone.utc) if paid else None)
                db.add(order)
                db.flush()
                db.add(RegularOrderLine(order_id=order.id, food_item_id=food.id, name=food.name,
                                       quantity=1, unit_price_rupees=95))
                order_ids.append(order.id)
            worker_id = db.scalar(select(Customer.id).where(Customer.email == staff_data["email"]))
            db.add(KitchenTask(booking_id=bookings["Delivery"], status="preparing", updated_by=worker_id,
                               updated_at=now.astimezone(timezone.utc)))
            db.commit()

        queue = worker.get("/api/staff/queue")
        assert queue.status_code == 200
        payload = queue.json()
        assert not payload["menu_available"] and payload["tomorrow_forecast"] == 1
        assert {row["reference"] for row in payload["orders"]} == {
            f"MN-{bookings['Dining']}", f"MN-{bookings['Delivery']}", f"MN-{bookings['Problem']}", f"ORD-{order_ids[0]}"}
        assert all(not row["prepared"] for row in payload["orders"])

        def kitchen(kind, ident, status="ready", client=worker):
            return client.post(f"/api/staff/kitchen/{kind}/{ident}", json={"status": status})

        def verify(name, ident, client=worker, day=today):
            return client.post("/api/staff/attendance/verify", json={
                "customer": name, "booking_code": f"MN-{ident}", "service_date": day.isoformat()})

        dining = bookings["Dining"]
        assert kitchen("booking", dining, client=buyer).status_code == 403
        assert kitchen("booking", dining, "preparing").status_code == 422
        assert kitchen("booking", dining, "completed").status_code == 422
        assert kitchen("booking", bookings["Skipped"]).status_code == 409
        assert kitchen("booking", bookings["Uncharged"]).status_code == 409
        marked = kitchen("booking", dining)
        assert marked.status_code == 200 and marked.json()["prepared"]
        assert kitchen("booking", dining).json() == marked.json()
        assert verify("Wrong identity", dining).json()["result"] == "not_found"
        assert verify("Dining Fixture", dining, buyer).status_code == 403
        assert verify("Skipped Fixture", bookings["Skipped"]).json()["result"] == "cancelled"
        assert verify("Uncharged Fixture", bookings["Uncharged"]).json()["result"] == "ineligible"
        assert verify("Delivery Fixture", bookings["Delivery"]).json()["result"] == "ineligible"
        assert verify("Dining Fixture", dining, day=today-timedelta(days=1)).json()["result"] == "not_found"
        assert verify(buyer_data["mobile"], dining).json()["result"] == "verified"
        assert verify("Dining Fixture", dining).json()["result"] == "already_verified"
        row = next(row for row in worker.get("/api/staff/queue").json()["orders"] if row["id"] == dining and row["kind"] == "booking")
        assert row["prepared"] and row["kitchen_status"] == "ready"
        assert kitchen("order", order_ids[1]).status_code == 409

        def handover(kind, ident, action, **kwargs):
            return worker.post(f"/api/staff/handover/{kind}/{ident}", json={"action": action, **kwargs})

        paid_order = order_ids[0]
        assert handover("order", paid_order, "pickup", pickup_code="wrong").status_code == 409
        bulk = "/api/staff/kitchen/ready"
        date_body = {"service_date": today.isoformat()}
        assert buyer.post(bulk, json=date_body).status_code == 403
        assert worker.post(bulk, json=date_body, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
        assert worker.post(bulk, json={"service_date": str(today + timedelta(days=1))}).status_code == 409
        assert worker.post(bulk, json=date_body).json() == {"marked_ready": 3}
        assert worker.post(bulk, json=date_body).json() == {"marked_ready": 0}
        assert all(row["prepared"] for row in worker.get("/api/staff/queue").json()["orders"])
        history = buyer.get("/api/customer/history").json()
        receipt = next(row for row in history["orders"] if row["id"] == paid_order)
        code = receipt["pickup_code"]
        assert code.startswith("PK-") and code not in worker.get("/api/staff/queue").text
        assert kitchen("order", paid_order).json()["prepared"]
        repeated = buyer.get("/api/customer/history").json()["orders"]
        assert next(row for row in repeated if row["id"] == paid_order)["pickup_code"] == code
        assert handover("order", paid_order, "pickup", pickup_code="wrong").status_code == 400
        assert handover("order", paid_order, "pickup", pickup_code=code).json()["handover_status"] == "picked_up"
        assert kitchen("order", paid_order).json()["kitchen_status"] == "completed"
        assert handover("order", paid_order, "pickup", pickup_code=code).json()["handover_status"] == "picked_up"

        assert handover("booking", bookings["Delivery"], "deliver").status_code == 409
        assert handover("booking", bookings["Delivery"], "dispatch").json()["handover_status"] == "dispatched"
        assert handover("booking", bookings["Delivery"], "deliver").json()["handover_status"] == "delivered"
        assert handover("booking", bookings["Problem"], "problem").status_code == 422
        assert handover("booking", bookings["Problem"], "problem", reason="Fixture delivery problem").json()["handover_status"] == "problem"
        assert handover("booking", bookings["Problem"], "dispatch").status_code == 409
        history = buyer.get("/api/customer/history").json()
        assert history["meals"][0]["attendance_verified_at"]
        assert buyer.get("/api/customer/dashboard").json()["subscription"]["remaining_credits"] == 0
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(MealAttendance)) == 1
            assert db.scalar(select(func.count()).select_from(CreditEntry)) == 3
            assert db.scalar(select(func.count()).select_from(KitchenTask)) == 4
            assert remaining_credits(db, db.get(Subscription, subscription_id)) == 0
