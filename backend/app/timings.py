"""Effective-dated lunch schedules and their fixed cancellation policy."""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, select
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_START = "13:00"
DEFAULT_END = "15:00"
CUTOFF_HOURS = 2


class TimingProposal(Base):
    """Retain the previous proposal; its singleton also serializes schedule changes."""
    __tablename__ = "timing_proposals"
    __table_args__ = (CheckConstraint("id = 1", name="ck_single_timing_proposal"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    starts_at: Mapped[str | None] = mapped_column(String(5))
    ends_at: Mapped[str | None] = mapped_column(String(5))
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MealTiming(Base):
    __tablename__ = "meal_timings"
    __table_args__ = (CheckConstraint("starts_at >= '03:00' AND ends_at > starts_at",
                                      name="ck_meal_timing_range"),)
    effective_on: Mapped[date] = mapped_column(primary_key=True)
    starts_at: Mapped[str] = mapped_column(String(5))
    ends_at: Mapped[str] = mapped_column(String(5))
    updated_by: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def lock_timings(db, *, exclusive=False):
    """Acquire before subscription locks, so booking writes see a stable timetable."""
    db.execute(select(TimingProposal.id).where(TimingProposal.id == 1)
               .with_for_update(read=not exclusive)).scalar_one()


def timing_versions(db):
    return list(db.scalars(select(MealTiming).order_by(MealTiming.effective_on.desc())))


def timing_for(day, versions):
    row = next((item for item in versions if item.effective_on <= day), None)
    return (row.starts_at, row.ends_at) if row else (DEFAULT_START, DEFAULT_END)


def service_window(day, versions=()):
    start, end = timing_for(day, versions)
    service = datetime.combine(day, time.fromisoformat(start), tzinfo=IST)
    finish = datetime.combine(day, time.fromisoformat(end), tzinfo=IST)
    return service, finish, service - timedelta(hours=CUTOFF_HOURS)
