"""Optional integration tests using a uniquely named disposable PostgreSQL schema."""
import os
from datetime import datetime, time, timedelta
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app import accounts, database, self_service
from app.accounts import database_session
from app.main import app
from test_final_integration import (
    test_connected_system_workflow as connected_workflow,
    test_profile_and_password_recovery as profile_workflow,
)
from test_email_notifications import test_email_preferences_and_delivery as email_workflow
from test_meal_calendar import test_calendar_skips_ledger_and_authorization as calendar_workflow
from test_meal_timings import test_finalized_timing_workflow as timing_workflow
from test_qr_attendance import test_qr_attendance_workflow as qr_workflow
from test_service_preferences import test_service_preference_workflow as service_workflow
from test_food_orders import test_food_photo_workflow as photo_workflow
from test_refunds import test_admin_manual_refund_workflow as refund_workflow
from app.timings import IST


@pytest.fixture
def postgres_engine(monkeypatch):
    url = os.getenv("MEALNEXUS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set MEALNEXUS_TEST_DATABASE_URL to run the local PostgreSQL integration tests.")
    parsed = make_url(url)
    assert parsed.drivername == "postgresql+psycopg"
    assert parsed.host in ("localhost", "127.0.0.1", "::1")
    assert parsed.database in ("mealnexus", "mealnexus_test")
    schema = "chunk7_test_" + uuid4().hex
    assert schema.isidentifier() and schema.startswith("chunk7_test_")
    base = create_engine(parsed, hide_parameters=True)
    with base.begin() as connection:
        connection.execute(text("CREATE SCHEMA " + schema))
    isolated = create_engine(parsed, connect_args={"options": "-csearch_path=" + schema}, hide_parameters=True)
    try:
        with isolated.connect() as connection:
            assert connection.scalar(text("SELECT current_schema()")) == schema
        monkeypatch.setattr(database, "engine", isolated)
        config = Config("alembic.ini")
        command.upgrade(config, "0008_admin_controls")
        with isolated.begin() as connection:
            connection.execute(text("INSERT INTO customers (full_name,email,password_hash) "
                                    "VALUES ('Legacy Fixture','legacy@example.test','synthetic')"))
        command.upgrade(config, "0009_customer_completion")
        with isolated.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0009_customer_completion"
            assert connection.scalar(text("SELECT is_active FROM customers WHERE email='legacy@example.test'"))
            assert connection.scalar(text("SELECT count(*) FROM meal_plans")) == 3
        command.downgrade(config, "0008_admin_controls")
        command.upgrade(config, "head")
        with isolated.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0017_separate_menu_types"
            assert connection.scalar(text("SELECT is_active FROM customers WHERE email='legacy@example.test'"))
        command.downgrade(config, "0009_customer_completion")
        command.upgrade(config, "head")

        def testing_session():
            with Session(isolated) as db:
                yield db

        app.dependency_overrides[database_session] = testing_session
        yield isolated
    finally:
        app.dependency_overrides.pop(database_session, None)
        isolated.dispose()
        with base.begin() as connection:
            connection.execute(text("DROP SCHEMA " + schema + " CASCADE"))
        base.dispose()


def test_connected_system_postgresql(postgres_engine, monkeypatch):
    connected_workflow(postgres_engine, monkeypatch)


def test_email_workflow_postgresql(postgres_engine, monkeypatch):
    email_workflow(postgres_engine, monkeypatch)


def test_timing_workflow_postgresql(postgres_engine, monkeypatch):
    timing_workflow(postgres_engine, monkeypatch)


def test_calendar_workflow_postgresql(postgres_engine, monkeypatch):
    calendar_workflow(postgres_engine, monkeypatch)


def test_qr_workflow_postgresql(postgres_engine, monkeypatch):
    qr_workflow(postgres_engine, monkeypatch)


def test_service_preferences_postgresql(postgres_engine, monkeypatch):
    service_workflow(postgres_engine, monkeypatch)


def test_food_photos_postgresql(postgres_engine, monkeypatch):
    photo_workflow(postgres_engine, monkeypatch)


def test_refunds_postgresql(postgres_engine, monkeypatch):
    refund_workflow(postgres_engine, monkeypatch)


def test_paid_subscription_migration_and_concurrency(postgres_engine):
    from test_admin_controls import admin_fixture, client
    from app.subscriptions import local_today
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0012_attendance_qr")
    today = local_today()
    with postgres_engine.begin() as db:
        customer = db.scalar(text("SELECT id FROM customers WHERE email='legacy@example.test'"))
        statement = text("INSERT INTO subscriptions (customer_id,plan_name,price_rupees,credits,starts_on,ends_on,confirmed_at) "
                         "VALUES (:customer,'Legacy Plan',100,2,:starts,:ends,:paid) RETURNING id")
        paid = db.scalar(statement, {"customer": customer, "starts": today-timedelta(days=2),
                "ends": today-timedelta(days=1), "paid": datetime.now(IST)})
        pending = db.scalar(statement, {"customer": customer, "starts": today,
                "ends": today+timedelta(days=1), "paid": None})
    command.upgrade(cfg, "head")
    with postgres_engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM subscriptions WHERE customer_id=:customer"), {"customer": customer}) == 1
        assert db.scalar(text("SELECT subscription_id FROM subscription_payment_requests WHERE id=:paid"), {"paid": paid}) == paid
        assert db.scalar(text("SELECT subscription_id FROM subscription_payment_requests WHERE id=:pending"), {"pending": pending}) is None
    _, buyer_id, _ = admin_fixture(postgres_engine)
    with client("customer") as buyer:
        requests = [buyer.post("/api/customer/subscriptions", json={"plan": plan, "starts_on": str(today)}).json()["id"]
                    for plan in ("starter", "standard")]
        assert min(requests) > max(paid, pending)
    def confirm(request_id):
        with client("admin") as manager:
            return manager.post(f"/api/admin/counter-payments/{request_id}/confirm").status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(confirm, requests)) == [200, 409]
    with postgres_engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM subscriptions WHERE customer_id=:buyer"), {"buyer": buyer_id}) == 1


def test_legacy_timing_migration_postgresql(postgres_engine):
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0010_email_notifications")
    today = datetime.now(IST).date()
    past = today - timedelta(days=1)
    future = today + timedelta(days=2)
    with postgres_engine.begin() as db:
        customer_id = db.scalar(text("SELECT id FROM customers WHERE email='legacy@example.test'"))
        subscription_id = db.scalar(text("INSERT INTO subscriptions (customer_id,plan_name,price_rupees,credits,starts_on,ends_on,confirmed_at) "
            "VALUES (:customer,'Legacy Plan',100,2,:starts,:ends,:confirmed) RETURNING id"),
            {"customer": customer_id, "starts": past, "ends": future, "confirmed": datetime.combine(past, time(8), IST)})
        booking_ids = []
        for day in (past, future):
            booking_ids.append(db.scalar(text("INSERT INTO meal_bookings (subscription_id,service_date,service_at,cutoff_at) "
                "VALUES (:sub,:day,:service,:cutoff) RETURNING id"),
                {"sub": subscription_id, "day": day, "service": datetime.combine(day, time(13), IST),
                 "cutoff": datetime.combine(day, time(9), IST)}))
        db.execute(text("INSERT INTO credit_entries (booking_id,delta,created_at) VALUES (:booking,-1,:created)"),
                   {"booking": booking_ids[0], "created": datetime.combine(past, time(9, 1), IST)})
    command.upgrade(cfg, "head")
    with postgres_engine.connect() as db:
        old, new = db.execute(text("SELECT cutoff_at,service_end_at FROM meal_bookings WHERE subscription_id=:sub ORDER BY service_date"),
                              {"sub": subscription_id}).all()
        assert old.cutoff_at.astimezone(IST).time() == time(9) and old.service_end_at is None
        assert new.cutoff_at.astimezone(IST).time() == time(11)
        assert new.service_end_at.astimezone(IST).time() == time(15)
        assert db.scalar(text("SELECT count(*) FROM credit_entries WHERE booking_id=:booking"), {"booking": booking_ids[0]}) == 1


def test_profile_recovery_postgresql(postgres_engine, monkeypatch):
    profile_workflow(postgres_engine, monkeypatch)
    monkeypatch.setattr(accounts, "_attempts", {})
    captured = []
    monkeypatch.setattr(self_service, "deliver_reset", lambda email, token: captured.append(token))
    headers = {"X-MealNexus-Client": "web"}
    with TestClient(app, headers=headers) as client:
        assert client.post("/api/auth/forgot-password", json={"identifier": "fixture-0@example.test"}).status_code == 200
    assert len(captured) == 1

    def reset(password):
        with TestClient(app, headers=headers) as client:
            return client.post("/api/auth/reset-password", json={"token": captured[0], "new_password":password}).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(reset, ("fixture-concurrent-one","fixture-concurrent-two")))
    assert sorted(results) == [200, 400]


def test_menu_split_preserves_legacy_publication(postgres_engine):
    config = Config("alembic.ini")
    command.downgrade(config, "0016_order_refund_reviews")
    with postgres_engine.begin() as db:
        db.execute(text("""
            INSERT INTO food_items (name, description, category, price_rupees, subscription_lunch)
            VALUES ('Fixture Thali', '', 'Thali', 90, TRUE), ('Fixture Rice', '', 'Dal & Rice', 70, FALSE)
        """))
        db.execute(text("""
            INSERT INTO daily_menus (service_date, published_at, published_by)
            SELECT CURRENT_DATE, CURRENT_TIMESTAMP, id FROM customers WHERE email = 'legacy@example.test'
        """))
        db.execute(text("""
            INSERT INTO daily_menu_items
                (menu_id, food_item_id, name, description, category, price_rupees, subscription_lunch, available)
            SELECT day.id, item.id, item.name, item.description, item.category,
                item.price_rupees, item.subscription_lunch, TRUE
            FROM daily_menus AS day CROSS JOIN food_items AS item
        """))
    command.upgrade(config, "head")
    with postgres_engine.connect() as db:
        assert db.execute(text("""
            SELECT menu_type, item.name, item.price_rupees
            FROM daily_menus AS day JOIN daily_menu_items AS item ON day.id = item.menu_id
            ORDER BY menu_type, item.name
        """)).all() == [
            ("regular", "Fixture Rice", 70), ("regular", "Fixture Thali", 90),
            ("subscription", "Fixture Thali", 90),
        ]
    command.downgrade(config, "0016_order_refund_reviews")
    with postgres_engine.connect() as db:
        assert db.scalar(text("SELECT COUNT(*) FROM daily_menus")) == 1
        assert db.execute(text("""
            SELECT name, price_rupees, subscription_lunch FROM daily_menu_items ORDER BY name
        """)).all() == [("Fixture Rice", 70, False), ("Fixture Thali", 90, True)]
    command.upgrade(config, "head")
