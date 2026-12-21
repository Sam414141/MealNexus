from datetime import timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounts import COOKIE, Customer, CustomerSession, token_digest
from app.admin import InventoryMovement
from app.food import RegularOrder
from app.main import app
from app.meals import CreditEntry, make_booking, now_ist
from app.staff import MealAttendance
from app.subscriptions import Subscription, SubscriptionPaymentRequest, local_today
from test_customer_accounts import db_engine


def admin_fixture(db_engine):
    now = now_ist().astimezone(timezone.utc)
    with Session(db_engine) as db:
        users = [Customer(full_name=role.title() + " Fixture", email=role + "@example.test",
                          password_hash="fixture", is_admin=role == "admin", is_staff=role == "staff")
                 for role in ("admin", "customer", "staff")]
        db.add_all(users)
        db.flush()
        ids = [user.id for user in users]
        db.add_all([CustomerSession(digest=token_digest(role + "-fixture"), customer_id=user.id,
                                    expires_at=now + timedelta(hours=1))
                    for role, user in zip(("admin", "customer", "staff"), users)])
        db.commit()
    return ids


def client(role):
    return TestClient(app, headers={"X-MealNexus-Client": "web"}, cookies={COOKIE: role + "-fixture"})


def test_admin_access_and_account_status(db_engine):
    admin_id, customer_id, staff_id = admin_fixture(db_engine)
    with client("admin") as admin, client("customer") as customer, client("staff") as staff:
        for path in ("overview", "users", "plans", "timings", "inventory", "reports", "transactions", "delivery-pincodes"):
            assert admin.get("/api/admin/" + path).status_code == 200
            assert customer.get("/api/admin/" + path).status_code == 403
            assert staff.get("/api/admin/" + path).status_code == 403
        with TestClient(app) as anonymous:
            assert anonymous.get("/api/admin/users").status_code == 401
        assert admin.post(f"/api/admin/users/{admin_id}/status", json={"active": False}).status_code == 403
        assert customer.post(f"/api/admin/users/{staff_id}/status", json={"active": False}).status_code == 403
        assert admin.post(f"/api/admin/users/{customer_id}/status", json={"active": False},
                          headers={"Origin": "https://invalid.example"}).status_code == 403
        assert admin.post(f"/api/admin/users/{customer_id}/status", json={"active": False}).status_code == 200
        assert customer.get("/api/auth/session").status_code == 401
        assert admin.post(f"/api/admin/users/{customer_id}/status", json={"active": True}).status_code == 200
        assert customer.get("/api/auth/session").status_code == 401
        assert admin.post(f"/api/admin/users/{staff_id}", json={"full_name": "Edited Fixture",
                          "email": "edited@example.test", "mobile": "9876543210"}).status_code == 200
        assert "password" not in admin.get("/api/admin/users").text


def test_plan_terms_are_snapshotted(db_engine):
    admin_fixture(db_engine)
    today = local_today()
    with client("admin") as admin, client("customer") as buyer:
        plan = buyer.get("/api/customer/plans").json()["plans"]["standard"]
        selected = buyer.post("/api/customer/subscriptions", json={"plan": "standard",
                              "starts_on": str(today), "expected_version": plan["version"]})
        assert selected.status_code == 201
        changed = {"name": "Changed Plan", "price_rupees": 2500, "credits": 25, "days": 35,
                   "active": True, "version": plan["version"]}
        assert admin.post("/api/admin/plans/standard", json=changed).status_code == 200
        assert admin.post("/api/admin/plans/standard", json=changed).status_code == 409
        old = buyer.get("/api/customer/plans").json()["payment_requests"][0]
        assert (old["plan_name"], old["price_rupees"], old["credits"]) == ("Standard Lunch Plan", 2400, 30)
        later = str(today + timedelta(days=40))
        assert buyer.post("/api/customer/subscriptions", json={"plan": "standard", "starts_on": later,
                          "expected_version": plan["version"]}).status_code == 409
        latest = buyer.get("/api/customer/plans").json()["plans"]["standard"]
        assert buyer.post("/api/customer/subscriptions", json={"plan": "standard", "starts_on": later,
                          "expected_version": latest["version"]}).json()["price_rupees"] == 2500
        assert admin.post("/api/admin/plans", json={"name": "New Plan", "price_rupees": 100,
                          "credits": 10, "days": 1}).status_code == 422
        request = {"name": "New Plan", "price_rupees": 100, "credits": 1, "days": 2, "request_id": str(uuid4())}
        new = admin.post("/api/admin/plans", json=request).json()
        assert admin.post("/api/admin/plans", json=request).json() == new
        assert admin.post("/api/admin/plans", json=dict(request, price_rupees=101)).status_code == 409
        assert new["key"] in buyer.get("/api/customer/plans").json()["plans"]
        assert admin.post("/api/admin/plans/" + new["key"], json=dict(changed, version=new["version"],
                          active=False)).status_code == 200
        assert new["key"] not in buyer.get("/api/customer/plans").json()["plans"]


def test_stock_edits_and_timing_schedule(db_engine):
    admin_fixture(db_engine)
    with client("admin") as admin:
        stock = {"name": "Rice Fixture", "unit": "kg", "quantity": "12.500", "reorder_level": "5", "reason": "Opening count"}
        response = admin.post("/api/admin/inventory", json=stock)
        assert response.status_code == 201
        item = response.json()
        assert not item["low_stock"]
        assert admin.post("/api/admin/inventory", json=stock).status_code == 409
        edit = {"quantity": "4.250", "reorder_level": "5", "reason": "Stock count", "version": item["version"]}
        path = f"/api/admin/inventory/{item['id']}"
        assert admin.post(path, json=dict(edit, quantity="-1")).status_code == 422
        response = admin.post(path, json=edit)
        assert response.status_code == 200 and response.json()["low_stock"]
        assert admin.post(path, json=edit).status_code == 409
        assert admin.get("/api/admin/overview").json()["low_stock"][0]["id"] == item["id"]
        effective_on = str(local_today() + timedelta(days=1))
        assert admin.post("/api/admin/timings", json={"starts_at": "15:00", "ends_at": "14:00", "effective_on": effective_on}).status_code == 422
        assert admin.post("/api/admin/timings", json={"starts_at": "12:00", "ends_at": "14:00"}).status_code == 422
        scheduled = admin.post("/api/admin/timings", json={"starts_at": "12:00", "ends_at": "14:00", "effective_on": effective_on})
        assert scheduled.status_code == 200 and scheduled.json()["cutoff"] == "11:00"
        assert admin.get("/api/admin/timings").json()["scheduled"][0]["starts_at"] == "12:00"
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(InventoryMovement)) == 2
            assert db.scalar(select(func.sum(InventoryMovement.delta))) == 4.25


def test_report_revenue_and_attendance(db_engine):
    admin_id, customer_id, staff_id = admin_fixture(db_engine)
    today = local_today()
    now = now_ist().astimezone(timezone.utc)
    with Session(db_engine) as db:
        sub = Subscription(customer_id=customer_id, plan_name="Fixture", price_rupees=100,
                           credits=2, starts_on=today, ends_on=today + timedelta(days=1), confirmed_at=now)
        db.add(sub)
        db.flush()
        booking = make_booking(sub.id, today)
        db.add(booking)
        db.flush()
        db.add(CreditEntry(booking_id=booking.id, delta=-1, created_at=now))
        db.add(MealAttendance(booking_id=booking.id, staff_id=staff_id, verified_at=now))
        db.add(SubscriptionPaymentRequest(customer_id=customer_id, plan_name="Pending", price_rupees=500,
                            credits=1, starts_on=today, ends_on=today, payment_method="counter"))
        db.add(RegularOrder(customer_id=customer_id, request_id="report-fixture", service_date=today,
                            created_at=now, fulfillment="dine_in", instructions="", total_rupees=55,
                            payment_method="counter", confirmed_at=now, confirmed_by=admin_id))
        db.commit()
    with client("admin") as admin:
        report = admin.get("/api/admin/reports").json()
        assert report["subscription_revenue"] == 100
        assert report["regular_revenue"] == 55
        assert report["total_revenue"] == 155
        assert report["charged"] == report["attended"] == 1
        assert report["active_plans"] == 1 and report["exhausted_plans"] == 0
        assert sum(week["charged"] for week in report["weeks"]) == 1
        transactions = admin.get("/api/admin/transactions").json()["transactions"]
        assert len(transactions) == 3
        assert sum(row["amount"] for row in transactions if row["status"] == "paid") == 155
        assert admin.get("/api/admin/overview").json()["pending_kitchen"] == 2
