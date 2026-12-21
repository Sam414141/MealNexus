from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, update
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.accounts import COOKIE, CustomerSession, database_session
from app.database import Base
from app.main import app


@pytest.fixture
def db_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    from app.subscriptions import MealPlan, PLANS
    with Session(engine) as db:
        db.add_all([MealPlan(key=key, **terms) for key, terms in PLANS.items()])
        from app.admin import TimingProposal
        db.add(TimingProposal(id=1))
        db.commit()
    def testing_session():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[database_session] = testing_session
    try:
        yield engine
    finally:
        app.dependency_overrides.pop(database_session)
        engine.dispose()


def test_customer_journey(db_engine):
    headers = {"X-MealNexus-Client": "web"}
    first = {"full_name": "Test One", "email": "ONE@example.test", "mobile": "+91 98765 43210",
             "password": "test-password-1"}
    second = dict(first, full_name="Test Two", email="two@example.test", mobile="9123456789")
    with TestClient(app, headers=headers) as a, TestClient(app, headers=headers) as b:
        assert a.get("/api/customer/dashboard").status_code == 401
        assert a.post("/api/auth/register", json=first).status_code == 201
        assert a.post("/api/auth/register", json=dict(second, email=first["email"].lower())).status_code == 409
        assert a.post("/api/auth/register", json=dict(second, mobile="9876543210")).status_code == 409
        assert b.post("/api/auth/register", json=second).status_code == 201
        login = {"identifier": first["email"].lower(), "password": first["password"]}
        assert a.post("/api/auth/signin", json=dict(login, password="incorrect")).status_code == 401
        response = a.post("/api/auth/signin", json=login)
        assert response.status_code == 200
        assert "httponly" in response.headers["set-cookie"].lower()
        assert "max-age" not in response.headers["set-cookie"].lower()
        saved = a.cookies.get(COOKIE)
        response = b.post("/api/auth/signin", json=dict(login, identifier=second["mobile"], remember=True))
        assert response.status_code == 200
        assert "max-age" in response.headers["set-cookie"].lower()
        other = b.get("/api/customer/dashboard").json()["customer"]
        mine = a.get("/api/customer/dashboard", params={"customer_id": other["id"]})
        assert mine.json()["customer"]["full_name"] == first["full_name"]
        assert other["full_name"] == second["full_name"]
        assert mine.json()["subscription"] is None
        assert a.get("/api/admin/dashboard").status_code == 403
        assert mine.headers["cache-control"] == "no-store"
        assert a.post("/api/auth/signout").status_code == 200
        assert a.get("/api/customer/dashboard", headers={"Cookie": f"{COOKIE}={saved}"}).status_code == 401
        assert b.get("/api/customer/dashboard").status_code == 200
        with Session(db_engine) as db:
            db.execute(update(CustomerSession).values(expires_at=datetime.now(timezone.utc) - timedelta(days=1)))
            db.commit()
        assert b.get("/api/customer/dashboard").status_code == 401


def test_write_controls_and_validation(db_engine):
    with TestClient(app) as client:
        assert client.post("/api/auth/signout").status_code == 403
        headers = {"X-MealNexus-Client": "web", "Origin": "https://untrusted.invalid"}
        assert client.post("/api/auth/signout", headers=headers).status_code == 403
        body = {"email": "broken", "mobile": "not-mobile", "full_name": "A", "password": "private"}
        response = client.post("/api/auth/register", headers={"X-MealNexus-Client": "web"}, json=body)
        assert response.status_code == 422
        assert "private" not in response.text


def test_counter_subscription_flow(db_engine, monkeypatch):
    from app.accounts import Customer
    from app import subscriptions
    from app.subscriptions import local_today, Subscription, SubscriptionPaymentRequest
    payload = {"plan": "standard", "starts_on": local_today().isoformat()}
    credentials = {"email": "buyer@example.test", "mobile": "9876543210",
                   "full_name": "Buyer", "password": "sample-password"}
    headers = {"X-MealNexus-Client": "web"}
    with TestClient(app, headers=headers) as buyer, TestClient(app, headers=headers) as admin:
        assert buyer.get("/api/customer/plans").status_code == 401
        for client, details in [(buyer, credentials), (admin, dict(credentials, email="admin@example.test", mobile="9123456789"))]:
            assert client.post("/api/auth/register", json=details).status_code == 201
            assert client.post("/api/auth/signin", json={"identifier": details["email"], "password": details["password"]}).status_code == 200
        with Session(db_engine) as db:
            db.execute(update(Customer).where(Customer.email == "admin@example.test").values(is_admin=True))
            db.commit()
        result = buyer.post("/api/customer/subscriptions", json=payload)
        assert result.status_code == 201
        order = result.json()
        assert order["status"] == "pending_payment"
        assert order["price_rupees"] == 2400
        assert buyer.post("/api/customer/subscriptions", json=payload).json()["id"] == order["id"]
        assert buyer.get("/api/customer/dashboard").json()["subscription"] is None
        assert buyer.get("/api/customer/dashboard").json()["pending_subscriptions"] == []
        assert buyer.get("/api/customer/plans").json()["subscriptions"] == []
        assert buyer.get("/api/customer/plans").json()["payment_requests"][0]["id"] == order["id"]
        alternate = buyer.post("/api/customer/subscriptions", json=dict(payload, plan="starter")).json()
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(Subscription)) == 0
            assert db.scalar(select(func.count()).select_from(SubscriptionPaymentRequest)) == 2
        assert buyer.get("/api/admin/counter-payments").status_code == 403
        assert admin.get("/api/customer/plans").status_code == 403
        assert buyer.post("/api/customer/subscriptions", json=dict(payload, price_rupees=1)).status_code == 422
        assert buyer.post("/api/customer/subscriptions", json=dict(payload, starts_on="2000-01-01")).status_code == 422
        confirm = f"/api/admin/counter-payments/{order['id']}/confirm"
        assert buyer.post(confirm).status_code == 403
        assert admin.get("/api/admin/counter-payments").json()[0]["id"] == order["id"]
        paid = admin.post(confirm).json()
        assert paid["status"] == "active"
        assert admin.post(confirm).json() == paid
        assert admin.post(f"/api/admin/counter-payments/{alternate['id']}/confirm").status_code == 409
        assert buyer.get("/api/customer/dashboard").json()["subscription"]["credits"] == 30
        history = admin.get("/api/admin/counter-payments", params={"include_history": True}).json()
        assert any(item["payment_status"] == "paid" and item["confirmed_at"] for item in history)
        future_date = (local_today() + timedelta(days=40)).isoformat()
        future = buyer.post("/api/customer/subscriptions", json=dict(payload, starts_on=future_date))
        assert future.status_code == 409
        assert buyer.post("/api/customer/subscriptions", json=payload).status_code == 409
        assert buyer.get("/api/customer/dashboard").json()["subscription"]["id"] == paid["id"]
        monkeypatch.setattr(subscriptions, "local_today", lambda: datetime.fromisoformat(future_date).date())
        future = buyer.post("/api/customer/subscriptions", json=dict(payload, starts_on=future_date))
        assert future.status_code == 201
        future_id = future.json()["id"]
        assert admin.post(f"/api/admin/counter-payments/{future_id}/confirm").json()["status"] == "active"
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(Subscription)) == 2


def test_razorpay_confirmation_and_recovery(db_engine, monkeypatch):
    import hashlib
    import hmac
    from app import razorpay_gateway as gateway
    from app.accounts import Customer
    from app.subscriptions import local_today, Subscription, SubscriptionPaymentRequest

    monkeypatch.setattr(gateway, "RAZORPAY_KEY_ID", "rzp_test_fixture")
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_SECRET", "fixture-secret")
    orders = {}
    payments = {}

    def provider(path, payload=None):
        if path == "orders":
            key = f"order_fixture{len(orders) + 1}"
            order = {"id": key, "amount": payload["amount"], "currency": "INR",
                     "status": "created", "amount_paid": 0}
            orders[key] = order
            return order
        if path.startswith("orders/"):
            key = path.split("/")[1]
            if path.endswith("/payments"):
                return {"items": [payment for payment in payments.values() if payment["order_id"] == key]}
            return orders[key]
        key = path.split("/")[1]
        payment = payments[key]
        if path.endswith("/capture"):
            assert payload == {"amount": payment["amount"], "currency": "INR"}
            payment.update(status="captured", captured=True)
        return payment

    monkeypatch.setattr(gateway, "request", provider)
    headers = {"X-MealNexus-Client": "web"}
    details = {"email": "online@example.test", "mobile": "9876543210", "full_name": "Online Buyer",
               "password": "fixture-password"}
    with TestClient(app, headers=headers) as buyer, TestClient(app, headers=headers) as other, TestClient(app, headers=headers) as admin:
        for client, account in (
            (buyer, details),
            (other, dict(details, email="other@example.test", mobile="9123456789")),
            (admin, dict(details, email="admin@example.test", mobile="9823011450")),
        ):
            assert client.post("/api/auth/register", json=account).status_code == 201
            assert client.post("/api/auth/signin", json={"identifier": account["email"], "password": account["password"]}).status_code == 200
        with Session(db_engine) as db:
            db.execute(update(Customer).where(Customer.email == "admin@example.test").values(is_admin=True))
            db.commit()
        assert buyer.get("/api/customer/plans").json()["razorpay_available"] is True
        payload = {"plan": "starter", "starts_on": local_today().isoformat(), "payment_method": "razorpay"}
        response = buyer.post("/api/customer/subscriptions", json=payload)
        assert response.status_code == 201
        reservation = response.json()
        assert reservation["checkout"]["amount"] == 135000
        assert reservation["status"] == "pending_payment"
        order_id = reservation["checkout"]["order_id"]
        reserve_url = f"/api/customer/subscriptions/{reservation['id']}"
        assert buyer.post("/api/customer/subscriptions", json=payload).json()["id"] == reservation["id"]
        future = buyer.post("/api/customer/subscriptions", json=dict(
            payload, starts_on=(local_today() + timedelta(days=20)).isoformat(),
        )).json()
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(Subscription)) == 0
        assert other.post(reserve_url + "/resume-payment").status_code == 404
        assert admin.post(f"/api/admin/counter-payments/{reservation['id']}/confirm").status_code == 409
        assert admin.get("/api/admin/counter-payments").json() == []
        assert buyer.post(reserve_url + "/resume-payment").json()["checkout"]["order_id"] == order_id
        payment_id = "pay_fixture1"
        payment = {"id": payment_id, "order_id": order_id, "amount": 135000, "currency": "INR",
                   "status": "authorized", "captured": False, "amount_refunded": 0}
        payments[payment_id] = payment
        signature = hmac.new(b"fixture-secret", f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
        proof = {"razorpay_order_id": order_id, "razorpay_payment_id": payment_id, "razorpay_signature": signature}
        verify_url = reserve_url + "/verify-payment"
        assert buyer.post(verify_url, json=dict(proof, razorpay_signature="0" * 64)).status_code == 400
        assert other.post(verify_url, json=proof).status_code == 404
        payment["amount"] = 1
        assert buyer.post(verify_url, json=proof).status_code == 409
        assert buyer.get("/api/customer/dashboard").json()["subscription"] is None
        payment["amount"] = 135000
        confirmed = buyer.post(verify_url, json=proof)
        assert confirmed.status_code == 200
        assert confirmed.json()["status"] == "active"
        assert buyer.post(verify_url, json=proof).json()["confirmed_at"] == confirmed.json()["confirmed_at"]
        assert buyer.get("/api/customer/dashboard").json()["subscription"]["credits"] == 15
        history = admin.get("/api/admin/counter-payments", params={"include_history": True}).json()
        assert any(item["payment_method"] == "razorpay" and item["payment_status"] == "paid" for item in history)

        assert buyer.post("/api/customer/subscriptions", json=payload).status_code == 409
        # Previously opened checkout cannot capture while a plan is active. A late auto-capture is retained for review.
        future_url = f"/api/customer/subscriptions/{future['id']}/resume-payment"
        payments["pay_fixture2"] = dict(payment, id="pay_fixture2", order_id=future["checkout"]["order_id"],
                                        status="authorized", captured=False)
        assert buyer.post(future_url).status_code == 409
        assert payments["pay_fixture2"]["status"] == "authorized"
        payments["pay_fixture2"].update(status="captured", captured=True)
        review = buyer.post(future_url).json()
        assert review["status"] == "payment_review" and review["confirmed_at"] is None
        assert buyer.post(future_url).json()["status"] == "payment_review"
        assert buyer.get("/api/customer/dashboard").json()["upcoming_subscriptions"] == []
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(Subscription)) == 1
            assert db.get(SubscriptionPaymentRequest, future["id"]).razorpay_payment_id == "pay_fixture2"
        # Captured payments remain recoverable for eligible customers after a missed browser callback.
        future = other.post("/api/customer/subscriptions", json=dict(
            payload, starts_on=(local_today() + timedelta(days=30)).isoformat(),
        )).json()
        payments["pay_fixture3"] = dict(payment, id="pay_fixture3", order_id=future["checkout"]["order_id"])
        recovered = other.post(f"/api/customer/subscriptions/{future['id']}/resume-payment").json()
        assert recovered["status"] == "scheduled"
        assert recovered["confirmed_at"] and "checkout" not in recovered
        other_plan = other.post("/api/customer/subscriptions", json={
            "plan": "starter", "starts_on": (local_today() + timedelta(days=2)).isoformat(),
        }).json()
        other_paid = admin.post(f"/api/admin/counter-payments/{other_plan['id']}/confirm")
        assert other_paid.status_code == 200
        other_dashboard = other.get("/api/customer/dashboard").json()
        assert other_dashboard["subscription"] is None
        assert other_dashboard["upcoming_subscriptions"][0]["id"] == other_paid.json()["id"]
        assert other_dashboard["pending_subscriptions"] == []
        assert other_dashboard["upcoming_subscriptions"][1]["id"] == recovered["id"]


def test_razorpay_live_keys_are_disabled(monkeypatch):
    from app import razorpay_gateway as gateway
    from fastapi import HTTPException
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_ID", "rzp_live_fixture")
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_SECRET", "fixture-secret")
    assert not gateway.available()
    with pytest.raises(HTTPException) as error:
        gateway.create_order(135000)
    assert error.value.status_code == 503
