import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import main
from app.accounts import database_session
from app.database import Base
from app.subscriptions import MealPlan, PLANS
from app.timings import TimingProposal


@pytest.fixture
def db_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([MealPlan(key=key, **terms) for key, terms in PLANS.items()])
        db.add(TimingProposal(id=1))
        db.commit()

    def testing_session():
        with Session(engine) as db:
            yield db

    main.app.dependency_overrides[database_session] = testing_session
    try:
        yield engine
    finally:
        main.app.dependency_overrides.pop(database_session, None)
        engine.dispose()


@pytest.fixture(autouse=True)
def disable_local_scheduler(monkeypatch):
    """Keep TestClient lifespans isolated from the developer's local scheduler."""
    monkeypatch.setattr(main, "MEAL_SCHEDULER_ENABLED", False)
    monkeypatch.setattr(main, "delivery_available", lambda: False)
    from app import mail_transport
    def blocked_external_mail(*args, **kwargs):
        raise AssertionError("Tests must use a synthetic SMTP transport.")
    monkeypatch.setattr(mail_transport, "send", blocked_external_mail)
