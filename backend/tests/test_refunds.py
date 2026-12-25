from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import meals, razorpay_gateway as gateway
from app.accounts import Customer
from app.food import RegularOrder
from app.meals import CreditEntry, MealBooking, make_booking
from app.subscriptions import Subscription, SubscriptionPaymentRequest, local_today
from test_admin_controls import admin_fixture, client


def test_refund_request_ownership(db_engine):
    _, customer_id, _ = admin_fixture(db_engine)
    today = local_today()
    now = datetime.now(timezone.utc)
    with Session(db_engine) as db:
        stranger = Customer(full_name="Other Fixture", email="other-refund@example.test", password_hash="fixture")
        db.add(stranger)
        db.flush()
        order_fields = {"request_id": str(uuid4()), "service_date": today, "created_at": now,
                        "fulfillment": "takeaway", "instructions": "", "total_rupees": 100, "payment_method": "counter"}
        paid = RegularOrder(customer_id=customer_id, **order_fields, confirmed_at=now)
        pending = RegularOrder(customer_id=customer_id, **dict(order_fields, request_id=str(uuid4())))
        cancelled = RegularOrder(customer_id=customer_id, **dict(order_fields, request_id=str(uuid4())), cancelled_at=now)
        foreign = RegularOrder(customer_id=stranger.id, **dict(order_fields, request_id=str(uuid4())), confirmed_at=now)
        subscription = Subscription(customer_id=customer_id, plan_name="Fixture plan", price_rupees=1350, credits=15,
                                    starts_on=today + timedelta(days=1), ends_on=today + timedelta(days=20), confirmed_at=now)
        db.add_all((paid, pending, cancelled, foreign, subscription))
        db.flush()
        plan_fields = {"customer_id": customer_id, "plan_name": "Fixture plan", "price_rupees": 1350,
                       "credits": 15, "ends_on": subscription.ends_on, "payment_method": "counter"}
        linked = SubscriptionPaymentRequest(**plan_fields, starts_on=subscription.starts_on,
                                            paid_at=now, subscription_id=subscription.id)
        checkout = SubscriptionPaymentRequest(**plan_fields, starts_on=today)
        closed = SubscriptionPaymentRequest(**plan_fields, starts_on=today - timedelta(days=1))
        captured = SubscriptionPaymentRequest(**plan_fields, starts_on=today, paid_at=now)
        db.add_all((linked, checkout, closed, captured))
        db.commit()
        paid_id, pending_id, cancelled_id, foreign_id = paid.id, pending.id, cancelled.id, foreign.id
        subscription_id, checkout_id, closed_id, captured_id = subscription.id, checkout.id, closed.id, captured.id
    with client("customer") as buyer, client("admin") as admin, client("staff") as worker:
        history_path = "/api/customer/purchase-history"
        response = buyer.get(history_path)
        assert response.status_code == 200
        assert worker.get(history_path).status_code == 403
        assert admin.get(history_path).status_code == 403
        history = response.json()["purchases"]
        assert [row["date"] for row in history] == sorted((row["date"] for row in history), reverse=True)
        assert {(row["source"], row["reference_id"]): (row["payment_status"], row["can_request_refund"]) for row in history} == {
            ("order", paid_id): ("paid", True),
            ("order", pending_id): ("pending", False),
            ("order", cancelled_id): ("cancelled", False),
            ("subscription", subscription_id): ("paid", True),
            ("payment_request", checkout_id): ("pending_payment", False),
            ("payment_request", closed_id): ("payment_window_closed", False),
            ("payment_request", captured_id): ("payment_review", True),
        }
        payments = buyer.get("/api/customer/refunds").json()["payments"]
        assert {(item["source"], item["reference_id"]) for item in payments} == {
            ("order", paid_id), ("subscription", subscription_id), ("payment_request", captured_id)}
        body = {"source": "order", "reference_id": paid_id, "reason": "Synthetic exceptional request"}
        assert worker.post("/api/customer/refunds", json=body).status_code == 403
        assert buyer.get("/api/admin/refunds").status_code == 403
        assert buyer.post("/api/customer/refunds", json=dict(body, reference_id=foreign_id)).status_code == 404
        assert buyer.post("/api/customer/refunds", json=dict(body, reference_id=pending_id)).status_code == 409
        response = buyer.post("/api/customer/refunds", json=body)
        assert response.status_code == 201
        review = response.json()
        assert review["amount_rupees"] == 100 and review["status"] == "pending"
        assert buyer.post("/api/customer/refunds", json=body).json()["id"] == review["id"]
        assert len(admin.get("/api/admin/refunds").json()["requests"]) == 1
        assert buyer.get("/api/customer/refunds").json()["requests"][0]["id"] == review["id"]
        purchase = next(row for row in buyer.get(history_path).json()["purchases"] if row["reference"] == f"ORD-{paid_id}")
        assert purchase["refund"]["id"] == review["id"] and not purchase["can_request_refund"]
        with Session(db_engine) as db:
            assert db.scalar(select(RegularOrder.confirmed_at).where(RegularOrder.id == paid_id)) is not None


def test_admin_manual_refund_workflow(db_engine, monkeypatch):
    _, customer_id, _ = admin_fixture(db_engine)
    today = local_today()
    now = datetime.now(timezone.utc)
    with Session(db_engine) as db:
        records = [RegularOrder(customer_id=customer_id, request_id=str(uuid4()), service_date=today,
            created_at=now, fulfillment="takeaway", instructions="", total_rupees=100,
            payment_method=method, confirmed_at=now) for method in ("counter", "razorpay")]
        records[1].razorpay_payment_id, records[1].razorpay_order_id = "pay_refundfixture", "order_refundfixture"
        unused = Subscription(customer_id=customer_id, plan_name="Unused fixture", price_rupees=1350, credits=15,
                              starts_on=today, ends_on=today+timedelta(days=19), confirmed_at=now)
        used = Subscription(customer_id=customer_id, plan_name="Used fixture", price_rupees=100, credits=1,
                            starts_on=today-timedelta(days=2), ends_on=today-timedelta(days=1), confirmed_at=now)
        db.add_all([*records, unused, used])
        db.flush()
        future = make_booking(unused.id, today+timedelta(days=1))
        past = make_booking(used.id, today-timedelta(days=1))
        db.add_all((future, past))
        db.flush()
        db.add(CreditEntry(booking_id=past.id, delta=-1, created_at=now))
        db.commit()
        order_id, online_id = [row.id for row in records]
        sub_id, used_id, future_id = unused.id, used.id, future.id

    monkeypatch.setattr(gateway, "RAZORPAY_KEY_ID", "rzp_test_refundfixture")
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_SECRET", "fixture-secret")
    provider = {"id": "rfnd_fixture", "payment_id": "pay_refundfixture", "amount": 10000,
                "currency": "INR", "status": "pending"}

    def provider_request(path, payload=None):
        assert path == "payments/pay_refundfixture/refunds/rfnd_fixture" and payload is None
        return provider

    monkeypatch.setattr(gateway, "request", provider_request)
    with client("customer") as buyer, client("admin") as admin, client("staff") as worker:
        def request(source, reference):
            result = buyer.post("/api/customer/refunds", json={"source": source, "reference_id": reference,
                                 "reason": "Synthetic exception"})
            assert result.status_code == 201
            return result.json()["id"]

        assert buyer.post("/api/customer/refunds", json={"source": "subscription", "reference_id": used_id,
                          "reason": "Already used"}).status_code == 409
        assert used_id not in [row["reference_id"] for row in buyer.get("/api/customer/refunds").json()["payments"]
                               if row["source"] == "subscription"]
        used_purchase = next(row for row in buyer.get("/api/customer/purchase-history").json()["purchases"]
                             if row["reference"] == f"SUB-{used_id}")
        assert used_purchase["plan_status"] == "expired" and not used_purchase["can_request_refund"]
        order_review = request("order", order_id)
        online_review = request("order", online_id)
        plan_review = request("subscription", sub_id)
        decision = {"decision": "approved", "reason": "Fixture administrator approval"}
        settle = {"reference": "CASH-REFUND-1"}
        assert admin.post(f"/api/admin/refunds/{order_review}/settle", json=settle).status_code == 409
        assert buyer.post(f"/api/admin/refunds/{order_review}/review", json=decision).status_code == 403
        for review_id in (order_review, online_review, plan_review):
            assert admin.post(f"/api/admin/refunds/{review_id}/review", json=decision).json()["status"] == "approved"
            assert admin.post(f"/api/admin/refunds/{review_id}/review", json=decision).json()["status"] == "approved"
        approved = next(row for row in buyer.get("/api/customer/purchase-history").json()["purchases"]
                        if row["reference"] == f"ORD-{order_id}")
        assert approved["payment_status"] == "paid" and approved["refund"]["status"] == "approved"
        assert worker.post(f"/api/staff/kitchen/order/{order_id}", json={"status": "preparing"}).status_code == 409
        assert not any(row["id"] == order_id and row["kind"] == "order" for row in worker.get("/api/staff/queue").json()["orders"])
        assert buyer.get("/api/customer/dashboard").json()["subscription"] is None
        assert buyer.post("/api/customer/subscriptions", json={"plan": "starter", "starts_on": str(today)}).status_code == 409
        assert buyer.post(f"/api/customer/calendar/{sub_id}/skip", json={"starts_on": str(today), "ends_on": str(today)}).status_code == 409
        with Session(db_engine) as db:
            held = db.get(Subscription, sub_id)
            assert held.refund_approved_at and not held.refunded_at
            assert db.get(MealBooking, future_id).closed_at
            meals.settle_and_schedule(db, held, meals.now_ist()+timedelta(days=2))
            assert db.scalar(select(CreditEntry.id).where(CreditEntry.booking_id == future_id)) is None

        assert admin.post(f"/api/admin/refunds/{order_review}/settle", json=settle).json()["status"] == "refunded"
        assert admin.post(f"/api/admin/refunds/{order_review}/settle", json=settle).json()["status"] == "refunded"
        assert admin.post(f"/api/admin/refunds/{plan_review}/settle", json=settle).status_code == 409
        assert admin.post(f"/api/admin/refunds/{plan_review}/settle", json={"reference": "CASH-REFUND-2"}).json()["status"] == "refunded"
        assert buyer.post("/api/customer/subscriptions", json={"plan": "starter", "starts_on": str(today)}).status_code == 201

        online_settle = {"reference": "rfnd_fixture"}
        assert admin.post(f"/api/admin/refunds/{online_review}/settle", json=online_settle).status_code == 409
        provider.update(status="processed", amount=1)
        assert admin.post(f"/api/admin/refunds/{online_review}/settle", json=online_settle).status_code == 409
        provider.update(amount=10000, payment_id="pay_other")
        assert admin.post(f"/api/admin/refunds/{online_review}/settle", json=online_settle).status_code == 409
        provider.update(payment_id="pay_refundfixture")
        assert admin.post(f"/api/admin/refunds/{online_review}/settle", json=online_settle).json()["status"] == "refunded"
        report = admin.get("/api/admin/reports").json()
        assert report["sales_refunds"] == 1550 and report["gross_receipts"] == 1650 and report["total_revenue"] == 100
        assert {row["payment_status"] for row in buyer.get("/api/customer/history").json()["orders"]} == {"refunded"}
        assert next(row for row in buyer.get("/api/customer/plans").json()["subscriptions"] if row["id"] == sub_id)["status"] == "refunded"
        settled = next(row for row in buyer.get("/api/customer/purchase-history").json()["purchases"]
                       if row["reference"] == f"ORD-{order_id}")
        assert settled["payment_status"] == "refunded" and settled["refund"]["refund_reference"] == "CASH-REFUND-1"


def test_subscription_refund_rechecks_credit_usage(db_engine):
    _, customer_id, _ = admin_fixture(db_engine)
    today = local_today()
    now = datetime.now(timezone.utc)
    with Session(db_engine) as db:
        subscription = Subscription(customer_id=customer_id, plan_name="Fixture plan", price_rupees=1350,
                                    credits=15, starts_on=today, ends_on=today+timedelta(days=19), confirmed_at=now)
        db.add(subscription)
        db.flush()
        booking = make_booking(subscription.id, today)
        db.add(booking)
        db.commit()
        sub_id, booking_id = subscription.id, booking.id
    with client("customer") as buyer, client("admin") as admin:
        review_id = buyer.post("/api/customer/refunds", json={"source": "subscription", "reference_id": sub_id,
                               "reason": "Fixture request before charge"}).json()["id"]
        with Session(db_engine) as db:
            db.add(CreditEntry(booking_id=booking_id, delta=-1, created_at=now))
            db.commit()
        assert not admin.get("/api/admin/refunds").json()["requests"][0]["can_approve"]
        assert admin.post(f"/api/admin/refunds/{review_id}/review", json={"decision": "approved", "reason": "Fixture"}).status_code == 409
        rejected = admin.post(f"/api/admin/refunds/{review_id}/review", json={"decision": "rejected", "reason": "Credit used"})
        assert rejected.json()["status"] == "rejected"
        purchase = buyer.get("/api/customer/purchase-history").json()["purchases"][0]
        assert purchase["refund"]["decision_reason"] == "Credit used" and not purchase["can_request_refund"]
        assert admin.post(f"/api/admin/refunds/{review_id}/settle", json={"reference": "NO-REFUND"}).status_code == 409
        assert buyer.get("/api/customer/dashboard").json()["subscription"]["remaining_credits"] == 14
