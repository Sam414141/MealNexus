import pytest

from app import main


@pytest.fixture(autouse=True)
def disable_local_scheduler(monkeypatch):
    """Keep TestClient lifespans isolated from the developer's local scheduler."""
    monkeypatch.setattr(main, "MEAL_SCHEDULER_ENABLED", False)
    monkeypatch.setattr(main, "delivery_available", lambda: False)
    from app import mail_transport
    def blocked_external_mail(*args, **kwargs):
        raise AssertionError("Tests must use a synthetic SMTP transport.")
    monkeypatch.setattr(mail_transport, "send", blocked_external_mail)
