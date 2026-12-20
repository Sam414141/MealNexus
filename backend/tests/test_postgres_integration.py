"""Optional integration tests using a uniquely named disposable PostgreSQL schema."""
import os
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
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0010_email_notifications"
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
