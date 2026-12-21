from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import meals, staff
from app.accounts import COOKIE, Customer, CustomerSession, token_digest
from app.main import app
from app.meals import CreditEntry, make_booking, service_times
from app.staff import AttendancePass, MealAttendance
from app.subscriptions import Subscription, local_today
from test_admin_controls import admin_fixture, client
from test_customer_accounts import db_engine


def test_qr_attendance_workflow(db_engine, monkeypatch):
    _, customer_id, _ = admin_fixture(db_engine)
    today = local_today()
    now = service_times(today)[1] + timedelta(minutes=1)
    monkeypatch.setattr(staff, "now_ist", lambda: now)
    monkeypatch.setattr(meals, "now_ist", lambda: now)
    headers = {"X-MealNexus-Client": "web"}
    with Session(db_engine) as db:
        other = Customer(full_name="Other Fixture", email="other-qr@example.test", password_hash="fixture")
        db.add(other)
        db.flush()
        db.add(CustomerSession(digest=token_digest("other-qr-session"), customer_id=other.id,
                               expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        bookings = []
        for owner in (customer_id, other.id):
            sub = Subscription(customer_id=owner, plan_name="Final Credit Fixture", price_rupees=100,
                               credits=1, starts_on=today, ends_on=today + timedelta(days=2),
                               confirmed_at=(now - timedelta(days=1)).astimezone(timezone.utc))
            db.add(sub)
            db.flush()
            booking = make_booking(sub.id, today)
            db.add(booking)
            db.flush()
            bookings.append(booking.id)
            db.add(CreditEntry(booking_id=booking.id, delta=-1, created_at=now.astimezone(timezone.utc)))
            if owner == customer_id:
                future = make_booking(sub.id, today + timedelta(days=1))
                db.add(future)
                db.flush()
                future_id = future.id
        db.commit()

    buyer_id, other_id = bookings
    issue = f"/api/customer/attendance/{buyer_id}/qr"
    verify = "/api/staff/attendance/qr"
    manual = {"customer": "Customer Fixture", "booking_code": f"MN-{buyer_id}", "service_date": str(today)}
    with client("customer") as buyer, client("staff") as worker, client("admin") as manager, \
         TestClient(app, headers=headers, cookies={COOKIE: "other-qr-session"}) as other, \
         TestClient(app, headers=headers) as anonymous:
        assert anonymous.post(issue).status_code == 401
        assert worker.post(issue).status_code == 403
        assert other.post(issue).status_code == 404
        assert buyer.post(f"/api/customer/attendance/{future_id}/qr").status_code == 409
        assert buyer.post(issue, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
        dashboard = buyer.get("/api/customer/dashboard").json()
        assert dashboard["attendance_meal"]["booking_reference"] == f"MN-{buyer_id}"
        assert dashboard["subscription"]["remaining_credits"] == 0
        first = buyer.post(issue)
        assert first.status_code == 200 and first.headers["cache-control"] == "no-store"
        token = first.json()["token"]
        assert token.startswith("MNQR-") and len(token) == 48
        assert buyer.post(verify, json={"token": token}).status_code == 403
        assert manager.post(verify, json={"token": token}).status_code == 403
        assert worker.post(verify, json={"token": token}, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
        with Session(db_engine) as db:
            row = db.get(AttendancePass, buyer_id)
            assert row.digest == token_digest(token) and row.session_digest == token_digest("customer-fixture")
            assert 0 < (meals.aware(row.expires_at) - datetime.now(timezone.utc)).total_seconds() <= 120
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        assert worker.post(verify, json={"token": token}).json() == {"result": "invalid_qr"}
        next_token = buyer.post(issue).json()["token"]
        final_token = buyer.post(issue).json()["token"]
        assert next_token != final_token
        assert worker.post(verify, json={"token": next_token}).json() == {"result": "invalid_qr"}
        assert worker.post(verify, json={"token": "MNQR-" + "A" * 43}).json() == {"result": "invalid_qr"}

        if db_engine.dialect.name == "postgresql":
            def submit(path, body):
                with client("staff") as second_worker:
                    return second_worker.post(path, json=body).json()["result"]
            with ThreadPoolExecutor(max_workers=2) as pool:
                qr_result = pool.submit(submit, verify, {"token": final_token})
                manual_result = pool.submit(submit, "/api/staff/attendance/verify", manual)
                assert sorted([qr_result.result(timeout=15), manual_result.result(timeout=15)]) == ["already_verified", "verified"]
        else:
            assert worker.post(verify, json={"token": final_token}).json()["result"] == "verified"
            assert worker.post("/api/staff/attendance/verify", json=manual).json()["result"] == "already_verified"
        assert worker.post(verify, json={"token": final_token}).json()["result"] == "already_verified"
        assert buyer.post(issue).status_code == 409
        assert buyer.get("/api/customer/dashboard").json()["attendance_meal"]["attendance_verified_at"]
        other_token = other.post(f"/api/customer/attendance/{other_id}/qr").json()["token"]
        assert other.post("/api/auth/signout").status_code == 200
        assert worker.post(verify, json={"token": other_token}).json() == {"result": "invalid_qr"}
        with Session(db_engine) as db:
            assert db.scalar(select(func.count()).select_from(MealAttendance)) == 1
            assert db.scalar(select(func.count()).select_from(CreditEntry)) == 2
