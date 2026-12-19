import pytest

from app import main


@pytest.fixture(autouse=True)
def disable_local_scheduler(monkeypatch):
    """Keep TestClient lifespans isolated from the developer's local scheduler."""
    monkeypatch.setattr(main, "MEAL_SCHEDULER_ENABLED", False)
