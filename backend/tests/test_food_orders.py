import base64
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import accounts, food, staff, razorpay_gateway as gateway
from app.accounts import Customer
from app.food import RegularOrder
from app.main import app
from app.meals import CreditEntry, make_booking
from app.subscriptions import Subscription, local_today
from app.timings import service_window
from test_admin_controls import admin_fixture, client as role_client


def test_food_photo_workflow(db_engine, monkeypatch):
    monkeypatch.setattr(accounts, "_attempts", {})
    headers = {"X-MealNexus-Client": "web"}
    with TestClient(app, headers=headers) as buyer, TestClient(app, headers=headers) as admin:
        for index, client in enumerate((buyer, admin)):
            email = f"photo-{index}@example.test"
            assert client.post("/api/auth/register", json={
                "full_name": f"Photo Fixture {index}", "email": email, "mobile": f"987654322{index}",
                "password": "photo-fixture-password",
            }).status_code == 201
            assert client.post("/api/auth/signin", json={
                "identifier": email, "password": "photo-fixture-password",
            }).status_code == 200
        with Session(db_engine) as db:
            db.execute(update(Customer).where(Customer.email == "photo-1@example.test").values(is_admin=True))
            db.commit()

        def encoded_photo(color):
            data = BytesIO()
            Image.new("RGB", (240, 160), color).save(data, format="PNG")
            return base64.b64encode(data.getvalue()).decode()

        dish = {"name": "Photo Fixture", "description": "Synthetic dish", "category": "Curry",
                "price_rupees": 70, "subscription_lunch": False}
        assert buyer.post("/api/admin/menu/items", json=dict(dish, photo_base64=encoded_photo("red"))).status_code == 403
        assert admin.post("/api/admin/menu/items", json=dict(dish, photo_base64="invalid")).status_code == 422
        item = admin.post("/api/admin/menu/items", json=dict(dish, photo_base64=encoded_photo("red"))).json()
        first_photo = item["photo_id"]
        photo_path = f"/api/menu/photos/{first_photo}"
        assert buyer.get(photo_path).status_code == 404
        assert admin.get(photo_path).headers["content-type"] == "image/jpeg"
        publication = {"service_date": local_today().isoformat(), "item_ids": [item["id"]]}
        assert admin.post("/api/admin/menu/publish", json=publication).status_code == 200
        assert buyer.get("/api/customer/menu").json()["items"][0]["photo_id"] == first_photo
        photo = buyer.get(photo_path)
        assert photo.status_code == 200
        assert Image.open(BytesIO(photo.content)).format == "JPEG"
        edit_url = f"/api/admin/menu/items/{item['id']}"
        assert admin.post(edit_url, json=dish).json()["photo_id"] == first_photo
        second = admin.post(edit_url, json=dict(dish, photo_base64=encoded_photo("green"))).json()["photo_id"]
        assert second != first_photo
        assert buyer.get("/api/customer/menu").json()["items"][0]["photo_id"] == first_photo
        assert buyer.get(f"/api/menu/photos/{second}").status_code == 404
        assert admin.post("/api/admin/menu/publish", json=publication).status_code == 200
        assert buyer.get("/api/customer/menu").json()["items"][0]["photo_id"] == second
        assert buyer.get(f"/api/menu/photos/{second}").status_code == 200
        assert admin.post(edit_url, json=dict(dish, photo_base64=None)).json()["photo_id"] is None
        assert admin.post("/api/admin/menu/publish", json=publication).status_code == 200
        assert buyer.get("/api/customer/menu").json()["items"][0]["photo_id"] is None
        assert buyer.get(f"/api/menu/photos/{second}").status_code == 404


def test_menu_orders_and_isolation(db_engine, monkeypatch):
    monkeypatch.setattr(accounts, "_attempts", {})
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_ID", "rzp_test_fixture")
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_SECRET", "fixture-secret")
    provider_order = {"id": "order_foodfixture", "amount": 7000, "currency": "INR", "status": "created"}
    payment = {"id": "pay_foodfixture", "order_id": "order_foodfixture", "amount": 7000,
               "currency": "INR", "amount_refunded": 0, "status": "captured", "captured": True}

    def provider(path, payload=None):
        if path == "orders":
            assert payload["currency"] == "INR" and payload["amount"] == 7000
            return provider_order
        if path == "payments/pay_foodfixture":
            return payment
        raise AssertionError("Unexpected gateway request")

    monkeypatch.setattr(gateway, "request", provider)
    headers = {"X-MealNexus-Client": "web"}
    today = local_today()
    monkeypatch.setattr(food, "now_ist", lambda: service_window(today)[0])
    with TestClient(app, headers=headers) as buyer, TestClient(app, headers=headers) as other, TestClient(app, headers=headers) as admin:
        for index, client in enumerate((buyer, other, admin)):
            email = f"food-{index}@example.test"
            assert client.post("/api/auth/register", json={
                "full_name": f"Food Fixture {index}", "email": email, "mobile": f"987654321{index}",
                "password": "food-fixture-password",
            }).status_code == 201
            assert client.post("/api/auth/signin", json={
                "identifier": email, "password": "food-fixture-password",
            }).status_code == 200
        with Session(db_engine) as db:
            db.execute(update(Customer).where(Customer.email == "food-2@example.test").values(is_admin=True))
            db.commit()

        assert not buyer.get("/api/customer/menu").json()["published"]
        assert buyer.get("/api/admin/menu").status_code == 403
        assert admin.get("/api/customer/menu").status_code == 403
        dish = {"name": "Paneer Masala Fixture", "description": "Fixture", "category": "Curry",
                "price_rupees": 70, "subscription_lunch": False}
        assert buyer.post("/api/admin/menu/items", json=dish).status_code == 403
        assert admin.post("/api/admin/menu/items", json=dict(dish, price_rupees=-1)).status_code == 422
        first = admin.post("/api/admin/menu/items", json=dish).json()["id"]
        second = admin.post("/api/admin/menu/items", json=dict(dish, name="Thali Fixture", price_rupees=95,
                            category="Thali", subscription_lunch=True)).json()["id"]
        assert not buyer.get("/api/customer/menu").json()["items"]
        publication = {"service_date": today.isoformat(), "item_ids": [first, second],
                       "unavailable_ids": [second]}
        assert admin.post("/api/admin/menu/publish", json=dict(publication,
                          service_date=(today - timedelta(days=1)).isoformat())).status_code == 422
        assert admin.post("/api/admin/menu/publish", json=publication).status_code == 200
        menu = buyer.get("/api/customer/menu").json()
        assert menu["published"]
        assert {item["id"]: item["available"] for item in menu["items"]} == {first: True, second: False}

        body = {"request_id": str(uuid4()), "service_date": today.isoformat(),
                "lines": [{"food_item_id": first, "quantity": 2}], "expected_total_rupees": 140,
                "fulfillment": "takeaway", "instructions": "Fixture", "payment_method": "counter"}
        assert buyer.post("/api/customer/orders", json=dict(body, expected_total_rupees=1)).status_code == 409
        assert buyer.post("/api/customer/orders", json=dict(body, lines=[
            {"food_item_id": second, "quantity": 1}], expected_total_rupees=95)).status_code == 409
        assert buyer.post("/api/customer/orders", json=dict(body, fulfillment="delivery")).status_code == 422
        response = buyer.post("/api/customer/orders", json=body)
        assert response.status_code == 201
        order = response.json()
        assert order["total_rupees"] == 140 and order["payment_status"] == "pending"
        assert buyer.post("/api/customer/orders", json=body).json()["id"] == order["id"]
        assert buyer.post("/api/customer/orders", json=dict(body, instructions="changed")).status_code == 409
        assert other.get("/api/customer/history").json()["orders"] == []
        assert other.post(f"/api/customer/orders/{order['id']}/resume-payment").status_code == 404
        confirm_url = f"/api/admin/food-orders/{order['id']}/confirm"
        assert buyer.post(confirm_url).status_code == 403
        assert admin.post(confirm_url).json()["payment_status"] == "paid"
        assert admin.post(confirm_url).json()["payment_status"] == "paid"

        # Edit catalog without republishing, then publish; the paid receipt retains its price.
        assert admin.post(f"/api/admin/menu/items/{first}", json=dict(dish, price_rupees=80)).status_code == 200
        assert buyer.get("/api/customer/menu").json()["items"][0]["price_rupees"] == 70
        online = dict(body, request_id=str(uuid4()), lines=[{"food_item_id": first, "quantity": 1}],
                      expected_total_rupees=70, payment_method="razorpay")
        online_order = buyer.post("/api/customer/orders", json=online).json()
        assert online_order["checkout"]["order_id"] == "order_foodfixture"
        assert "checkout" not in buyer.post("/api/customer/orders", json=online).json()
        assert admin.post(f"/api/admin/food-orders/{online_order['id']}/confirm").status_code == 409
        verify_url = f"/api/customer/orders/{online_order['id']}/verify-payment"
        proof = {"razorpay_order_id": "order_foodfixture", "razorpay_payment_id": "pay_foodfixture",
                 "razorpay_signature": "0" * 64}
        assert buyer.post(verify_url, json=proof).status_code == 400
        proof["razorpay_signature"] = hmac.new(b"fixture-secret", b"order_foodfixture|pay_foodfixture",
                                                hashlib.sha256).hexdigest()
        assert other.post(verify_url, json=proof).status_code == 404
        assert buyer.post(verify_url, json=proof).json()["payment_status"] == "paid"
        assert buyer.post(verify_url, json=proof).json()["payment_status"] == "paid"
        assert admin.post("/api/admin/menu/publish", json=publication).status_code == 200
        assert buyer.get("/api/customer/menu").json()["items"][0]["price_rupees"] == 80
        saved = buyer.get("/api/customer/history").json()["orders"]
        assert {item["total_rupees"] for item in saved} == {70, 140}
        assert all(item["payment_status"] == "paid" for item in saved)
        assert len(admin.get("/api/admin/food-orders").json()["orders"]) == 2
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(RegularOrder)) == 2
            assert db.scalar(select(func.count()).select_from(CreditEntry)) == 0
            customer_id = db.scalar(select(Customer.id).where(Customer.email == "food-0@example.test"))
            admin_id = db.scalar(select(Customer.id).where(Customer.email == "food-2@example.test"))
            ended = today - timedelta(days=1)
            old = Subscription(customer_id=customer_id, plan_name="Expired Fixture", price_rupees=100,
                               credits=1, starts_on=ended, ends_on=ended,
                               confirmed_at=datetime.now(timezone.utc) - timedelta(days=2))
            db.add(old)
            db.flush()
            booking = make_booking(old.id, ended)
            booking.skip_requested_at = booking.cutoff_at - timedelta(minutes=1)
            db.add(booking)
            db.flush()
            db.add_all([
                CreditEntry(booking_id=booking.id, delta=-1, created_at=booking.cutoff_at + timedelta(minutes=1)),
                CreditEntry(booking_id=booking.id, delta=1, created_at=booking.cutoff_at + timedelta(minutes=2),
                            admin_id=admin_id, reason="Private correction fixture"),
            ])
            db.commit()
        response = buyer.get("/api/customer/history")
        assert response.json()["meals"][0]["date"] == ended.isoformat()
        assert response.json()["meals"][0]["credit_delta"] == 0
        assert response.json()["meals"][0]["corrected"]
        assert "Private correction fixture" not in response.text
        assert other.get("/api/customer/history").json()["meals"] == []


def test_regular_order_service_end(db_engine, monkeypatch):
    admin_fixture(db_engine)
    today = local_today()
    _, end, _ = service_window(today)
    clock = [end - timedelta(seconds=1)]
    for module in (food, staff):
        monkeypatch.setattr(module, "now_ist", lambda: clock[0])
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_ID", "rzp_test_fixture")
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_SECRET", "fixture-secret")
    payment = {"id": "pay_cutoff", "order_id": "order_cutoff", "amount": 10000,
               "currency": "INR", "amount_refunded": 0, "status": "authorized", "captured": False}

    def provider(path, payload=None):
        if path == "orders":
            return {"id": "order_cutoff", "amount": 10000, "currency": "INR", "status": "created"}
        if path == "payments/pay_cutoff":
            return payment
        if path == "orders/order_cutoff/payments":
            return {"items": [payment]}
        raise AssertionError("Payment capture must not be attempted after closing.")

    monkeypatch.setattr(gateway, "request", provider)
    with role_client("customer") as buyer, role_client("admin") as admin, role_client("staff") as worker:
        item = admin.post("/api/admin/menu/items", json={"name": "Cutoff Fixture", "description": "Test",
                          "category": "Thali", "price_rupees": 100}).json()["id"]
        assert admin.post("/api/admin/menu/publish", json={"service_date": str(today), "item_ids": [item]}).status_code == 200
        assert buyer.get("/api/customer/menu").json()["ordering_open"]
        body = {"service_date": str(today), "lines": [{"food_item_id": item, "quantity": 1}],
                "expected_total_rupees": 100, "fulfillment": "takeaway", "payment_method": "counter"}
        paid = buyer.post("/api/customer/orders", json=dict(body, request_id=str(uuid4()))).json()["id"]
        open_request = dict(body, request_id=str(uuid4()))
        pending = buyer.post("/api/customer/orders", json=open_request).json()["id"]
        online = buyer.post("/api/customer/orders", json=dict(body, request_id=str(uuid4()),
                            payment_method="razorpay")).json()["id"]
        assert admin.post(f"/api/admin/food-orders/{paid}/confirm").status_code == 200
        clock[0] = end
        assert not buyer.get("/api/customer/menu").json()["ordering_open"]
        assert buyer.post("/api/customer/orders", json=dict(body, request_id=str(uuid4()))).status_code == 409
        assert buyer.post("/api/customer/orders", json=open_request).json()["id"] == pending
        assert admin.post(f"/api/admin/food-orders/{pending}/confirm").status_code == 409
        assert admin.post(f"/api/admin/food-orders/{paid}/confirm").status_code == 200
        assert not admin.get("/api/admin/food-orders").json()["ordering_open"]
        transactions = admin.get("/api/admin/transactions").json()["transactions"]
        assert next(row for row in transactions if row["kind"] == "order" and row["id"] == pending)["status"] == "closed"
        assert worker.post(f"/api/customer/orders/{pending}/cancel").status_code == 403
        assert buyer.post(f"/api/customer/orders/{pending}/cancel").json()["payment_status"] == "cancelled"
        assert buyer.post(f"/api/customer/orders/{pending}/cancel").json()["payment_status"] == "cancelled"
        assert admin.post(f"/api/admin/food-orders/{pending}/confirm").status_code == 409
        assert buyer.post(f"/api/customer/orders/{paid}/cancel").status_code == 409
        proof = {"razorpay_order_id": "order_cutoff", "razorpay_payment_id": "pay_cutoff",
                 "razorpay_signature": hmac.new(b"fixture-secret", b"order_cutoff|pay_cutoff", hashlib.sha256).hexdigest()}
        assert buyer.post(f"/api/customer/orders/{online}/verify-payment", json=proof).status_code == 409
        assert buyer.post(f"/api/customer/orders/{online}/resume-payment").status_code == 409
        assert buyer.post(f"/api/customer/orders/{online}/cancel").status_code == 409
        payment.update(status="captured", captured=True)
        assert buyer.post(f"/api/customer/orders/{online}/resume-payment").json()["payment_status"] == "paid"
        assert worker.post(f"/api/staff/kitchen/order/{paid}", json={"status": "ready"}).json()["prepared"]
        order = next(row for row in buyer.get("/api/customer/history").json()["orders"] if row["id"] == paid)
        assert worker.post(f"/api/staff/handover/order/{paid}", json={"action": "pickup", "pickup_code": order["pickup_code"]}).status_code == 200


def test_cancelled_online_order_reconciles_late_capture(db_engine, monkeypatch):
    admin_fixture(db_engine)
    today = local_today()
    monkeypatch.setattr(food, "now_ist", lambda: service_window(today)[0])
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_ID", "rzp_test_fixture")
    monkeypatch.setattr(gateway, "RAZORPAY_KEY_SECRET", "fixture-secret")
    payments = []

    def provider(path, payload=None):
        if path == "orders":
            return {"id": "order_cancelled", "amount": 10000, "currency": "INR", "status": "created"}
        if path == "orders/order_cancelled/payments":
            return {"items": payments}
        if path == "orders/order_cancelled":
            return {"id": "order_cancelled", "amount": 10000, "amount_paid": 0, "currency": "INR", "status": "created"}
        if path == "payments/pay_delayed":
            return payments[0]
        raise AssertionError("Unexpected gateway action")

    monkeypatch.setattr(gateway, "request", provider)
    with role_client("customer") as buyer, role_client("admin") as admin, role_client("staff") as worker:
        item = admin.post("/api/admin/menu/items", json={"name": "Cancel Fixture", "description": "Test",
                          "category": "Thali", "price_rupees": 100}).json()["id"]
        assert admin.post("/api/admin/menu/publish", json={"service_date": str(today), "item_ids": [item]}).status_code == 200
        order = buyer.post("/api/customer/orders", json={"request_id": str(uuid4()), "service_date": str(today),
            "lines": [{"food_item_id": item, "quantity": 1}], "expected_total_rupees": 100,
            "fulfillment": "takeaway", "payment_method": "razorpay"}).json()
        order_id = order["id"]
        assert buyer.post(f"/api/customer/orders/{order_id}/cancel").json()["payment_status"] == "cancelled"
        assert "checkout" not in buyer.post(f"/api/customer/orders/{order_id}/resume-payment").json()
        payments.append({"id": "pay_delayed", "order_id": "order_cancelled", "amount": 10000, "currency": "INR",
                         "amount_refunded": 0, "status": "captured", "captured": True})
        result = buyer.post(f"/api/customer/orders/{order_id}/resume-payment").json()
        assert result["payment_status"] == "review" and "checkout" not in result
        assert worker.get("/api/staff/queue").json()["orders"] == []
        assert buyer.get("/api/customer/refunds").json()["payments"][0]["reference_id"] == order_id


def test_independent_menus_and_subscription_visibility(db_engine, monkeypatch):
    _, customer_id, _ = admin_fixture(db_engine)
    today = local_today()
    lunch = service_window(today)[0]
    monkeypatch.setattr(food, "now_ist", lambda: lunch)
    monkeypatch.setattr(staff, "now_ist", lambda: lunch)

    with role_client("admin") as admin, role_client("customer") as buyer, role_client("staff") as worker:
        image = BytesIO()
        Image.new("RGB", (20, 20), "green").save(image, format="PNG")
        photo = base64.b64encode(image.getvalue()).decode()
        subscription_dish = admin.post("/api/admin/menu/items", json={
            "name": "Included Thali", "description": "", "category": "Thali", "price_rupees": 90,
            "photo_base64": photo,
        }).json()
        regular_dish = admin.post("/api/admin/menu/items", json={
            "name": "Regular Rice", "description": "", "category": "Dal & Rice", "price_rupees": 70,
        }).json()
        photo_path = f"/api/menu/photos/{subscription_dish['photo_id']}"
        publisher = "/api/admin/menu/publish"
        base = {"service_date": str(today)}
        included = dict(base, menu_type="subscription", item_ids=[subscription_dish["id"]])
        regular = dict(base, menu_type="regular", item_ids=[regular_dish["id"]])
        assert buyer.post(publisher, json=included).status_code == 403
        assert worker.post(publisher, json=regular).status_code == 403
        assert admin.post(publisher, json=included).status_code == 200
        assert not buyer.get("/api/customer/menu").json()["published"]
        assert admin.post(publisher, json=regular).status_code == 200
        assert admin.get("/api/admin/menu?menu_type=subscription").json()["items"][0]["id"] == subscription_dish["id"]
        assert admin.get("/api/admin/menu?menu_type=regular").json()["items"][0]["id"] == regular_dish["id"]

        def assert_ineligible():
            menu = buyer.get("/api/customer/menu").json()
            assert [item["id"] for item in menu["items"]] == [regular_dish["id"]]
            assert "subscription_meal" not in menu
            assert buyer.get(photo_path).status_code == 404

        assert_ineligible()
        with Session(db_engine) as db:
            tomorrow = today + timedelta(days=1)
            plan = Subscription(customer_id=customer_id, plan_name="Fixture plan", price_rupees=1350,
                                credits=15, starts_on=tomorrow, ends_on=tomorrow,
                                confirmed_at=lunch - timedelta(days=1))
            db.add(plan)
            db.commit()
            plan_id = plan.id
        assert_ineligible()
        with Session(db_engine) as db:
            plan = db.get(Subscription, plan_id)
            plan.starts_on = plan.ends_on = today
            booking = make_booking(plan.id, today)
            db.add(booking)
            db.flush()
            db.add(CreditEntry(booking_id=booking.id, delta=-1, created_at=lunch))
            db.commit()

        menu = buyer.get("/api/customer/menu").json()
        assert menu["subscription_meal"]["scheduled"]
        assert [item["name"] for item in menu["subscription_meal"]["items"]] == ["Included Thali"]
        assert [item["name"] for item in menu["items"]] == ["Regular Rice"]
        assert buyer.get(photo_path).status_code == 200
        assert worker.get(photo_path).status_code == 404
        assert worker.get("/api/staff/queue").json()["menu_available"]

        body = dict(base, request_id=str(uuid4()), fulfillment="dine_in", payment_method="counter")
        order_url = "/api/customer/orders"
        assert buyer.post(order_url, json=dict(body, expected_total_rupees=90,
                          lines=[{"food_item_id": subscription_dish["id"], "quantity": 1}])).status_code == 409
        order = buyer.post(order_url, json=dict(body, expected_total_rupees=70,
                           lines=[{"food_item_id": regular_dish["id"], "quantity": 1}]))
        assert order.status_code == 201
        assert admin.post(f"/api/admin/food-orders/{order.json()['id']}/confirm").status_code == 200
        queue = worker.get("/api/staff/queue").json()["orders"]
        assert {row["kind"] for row in queue} == {"booking", "order"}

        assert admin.post(publisher, json=dict(regular, unavailable_ids=[regular_dish["id"]])).status_code == 200
        assert buyer.get("/api/customer/menu").json()["subscription_meal"]["items"][0]["available"]
        assert admin.post(publisher, json=dict(included, unavailable_ids=[subscription_dish["id"]])).status_code == 200
        assert not worker.get("/api/staff/queue").json()["menu_available"]
        assert len(worker.get("/api/staff/queue").json()["orders"]) == 2

        with Session(db_engine) as db:
            db.get(Subscription, plan_id).refund_approved_at = lunch
            db.commit()
        assert_ineligible()
        with Session(db_engine) as db:
            plan = db.get(Subscription, plan_id)
            plan.refund_approved_at = None
            plan.starts_on = plan.ends_on = today - timedelta(days=1)
            db.commit()
        assert_ineligible()
