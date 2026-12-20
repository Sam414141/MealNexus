from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event
import ssl

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import accounts, config, email_notifications, mail_transport, notifications
from app.accounts import Customer, token_digest
from app.email_notifications import EmailVerification, NotificationEmail
from app.main import app
from app.mail_transport import send as send_via_smtp
from app.notifications import Notification
from test_customer_accounts import db_engine
from test_final_integration import HEADERS, PASSWORD, register


@pytest.mark.parametrize("security,port", [("ssl", 465), ("starttls", 587)])
def test_secure_smtp_transport(monkeypatch, security, port):
    for key, value in {
        "SMTP_HOST": "smtp.example.test", "SMTP_FROM": "sender@example.test", "SMTP_PORT": port,
        "SMTP_SECURITY": security, "SMTP_USERNAME": "fixture", "SMTP_PASSWORD": "synthetic",
        "PASSWORD_RESET_ORIGIN": "http://localhost:5173",
    }.items():
        monkeypatch.setattr(config, key, value)
    calls = []

    class SyntheticSmtp:
        def __init__(self, host, used_port, *, timeout, context=None):
            assert (host, used_port) == ("smtp.example.test", port)
            calls.append("connect")
            if context:
                self.check_tls(context)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def check_tls(self, context):
            assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
            calls.append("tls")

        def starttls(self, *, context):
            self.check_tls(context)

        def login(self, username, password):
            assert (username, password) == ("fixture", "synthetic")
            calls.append("login")

        def send_message(self, message, *, to_addrs):
            assert to_addrs == ["recipient@example.test"]
            assert message["Message-ID"] == "<fixture@example.test>"
            calls.append("send")
            return {}

    monkeypatch.setattr(mail_transport.smtplib, "SMTP_SSL" if security == "ssl" else "SMTP", SyntheticSmtp)
    send_via_smtp("recipient@example.test", "Fixture", "Synthetic message", message_id="<fixture@example.test>")
    assert calls == ["connect", "tls", "login", "send"]
    monkeypatch.setattr(config, "PASSWORD_RESET_ORIGIN", "http://unsafe.example.test")
    with pytest.raises(ValueError):
        send_via_smtp("recipient@example.test", "Fixture", "Synthetic message")


def test_email_preferences_and_delivery(db_engine, monkeypatch):
    monkeypatch.setattr(accounts, "_attempts", {})
    monkeypatch.setattr(accounts, "_window_end", 0.0)
    for key, value in {
        "SMTP_HOST": "smtp.example.test", "SMTP_FROM": "sender@example.test",
        "SMTP_PORT": 465, "SMTP_SECURITY": "ssl", "SMTP_USERNAME": "fixture",
        "SMTP_PASSWORD": "synthetic", "PASSWORD_RESET_ORIGIN": "http://localhost:5173",
        "EMAIL_NOTIFICATIONS_ENABLED": True,
    }.items():
        monkeypatch.setattr(config, key, value)
    captured = []
    def capture(email, subject, body, **kwargs):
        captured.append((email, subject, body, kwargs))
    monkeypatch.setattr(mail_transport, "send", capture)
    monkeypatch.setattr(email_notifications, "engine", db_engine)

    with TestClient(app, headers=HEADERS) as client, TestClient(app, headers=HEADERS) as anonymous:
        customer = register(client, 0)
        path = "/api/customer/email/preferences"
        request = "/api/customer/email/verify-request"
        confirm = "/api/auth/verify-email"
        assert anonymous.post(path, json={"enabled": True}).status_code == 401
        assert client.post(path, json={"enabled": True}).status_code == 409
        assert client.post(request, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
        response = client.post(request)
        assert response.status_code == 200
        assert len(captured) == 1 and captured[0][0] == customer["email"]
        token = captured[0][2].split("#token=")[1].splitlines()[0]
        assert token not in response.text
        assert client.post(request).status_code == 200 and len(captured) == 1
        with Session(db_engine) as db:
            record = db.get(EmailVerification, token_digest(token))
            assert record and db.get(EmailVerification, token) is None
            customer_id = record.customer_id
        assert anonymous.post(confirm, json={"token": token}).status_code == 200
        assert anonymous.post(confirm, json={"token": token}).status_code == 400
        result = client.post(path, json={"enabled": True})
        assert result.status_code == 200 and result.json()["email_notifications_enabled"]
        now = datetime.now(timezone.utc)

        with Session(db_engine) as db:
            notifications.emit(db, customer_id, "historical", "plan", "Fixture", "Old", now - timedelta(days=1))
            notifications.emit(db, customer_id, "new", "payment", "Fixture", "New", now)
            notifications.emit(db, customer_id, "new", "payment", "Fixture", "New", now)
            db.commit()
            ids = list(db.scalars(select(NotificationEmail.notification_id)))
            assert len(ids) == 1
            notice_id = ids[0]
        def fail(*args, **kwargs):
            raise OSError("Synthetic SMTP outage")
        monkeypatch.setattr(mail_transport, "send", fail)
        email_notifications.email_tick()
        with Session(db_engine) as db:
            row = db.get(NotificationEmail, notice_id)
            assert row.status == "pending" and row.attempts == 1
            retry_at = email_notifications.aware(row.next_attempt_at)
        monkeypatch.setattr(mail_transport, "send", capture)
        email_notifications.email_tick()
        assert len(captured) == 1

        def deliver():
            with Session(db_engine) as db:
                email_notifications.deliver_notification(db, notice_id, retry_at)
        if db_engine.dialect.name == "postgresql":
            started, release = Event(), Event()
            def slow_capture(*args, **kwargs):
                capture(*args, **kwargs)
                started.set()
                assert release.wait(5)
            monkeypatch.setattr(mail_transport, "send", slow_capture)
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(deliver)
                try:
                    assert started.wait(5)
                    pool.submit(deliver).result(timeout=5)
                finally:
                    release.set()
                first.result(timeout=5)
            monkeypatch.setattr(mail_transport, "send", capture)
        else:
            deliver()
            deliver()
        assert len(captured) == 2 and captured[-1][3]["message_id"]
        with Session(db_engine) as db:
            assert db.get(NotificationEmail, notice_id).status == "sent"
            notifications.emit(db, customer_id, "pending", "plan", "Fixture", "Pending", now)
            db.commit()
        assert client.post(path, json={"enabled": False}).status_code == 200
        email_notifications.email_tick()
        with Session(db_engine) as db:
            pending = db.scalar(select(Notification.id).where(Notification.event_key == "pending"))
            assert db.get(NotificationEmail, pending).status == "cancelled"
        assert len(captured) == 2

        assert client.post(path, json={"enabled": True}).status_code == 200
        edited = {"full_name": customer["full_name"], "email": "changed@example.test", "mobile": customer["mobile"],
                  "current_password": PASSWORD}
        result = client.post("/api/customer/profile", json=edited)
        assert result.status_code == 200
        with Session(db_engine) as db:
            row = db.get(Customer, customer_id)
            assert row.email_verified_at is None and row.email_notifications_since is None
        assert client.post(request).status_code == 200
        expired = captured[-1][2].split("#token=")[1].splitlines()[0]
        with Session(db_engine) as db:
            db.get(EmailVerification, token_digest(expired)).expires_at = now - timedelta(seconds=1)
            db.commit()
        assert anonymous.post(confirm, json={"token": expired}).status_code == 400
        monkeypatch.setattr(config, "SMTP_FROM", "")
        assert client.post(request).status_code == 503
        assert client.post(path, json={"enabled": True}).status_code == 503
