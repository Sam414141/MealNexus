from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.accounts import COOKIE, CustomerSession, database_session
from app.database import Base
from app.main import app


@pytest.fixture
def db_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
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
