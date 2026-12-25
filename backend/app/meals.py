"""Lunch scheduling and auditable prepaid credit transactions."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .accounts import Customer, allow_write, database_session
from .database import Base, engine
from .delivery import ServiceMode, delivery_profile, select_delivery
from .subscriptions import Subscription, admin_account, customer_account, describe
from .timings import IST, CUTOFF_HOURS, lock_timings, service_window, timing_for, timing_versions

WINDOW = 7
router = APIRouter(prefix="/api")


class MealBooking(Base):
    __tablename__ = "meal_bookings"
    __table_args__ = (
        UniqueConstraint("subscription_id", "service_date", name="uq_meal_booking_day"),
        CheckConstraint("service_mode IN ('dine_in', 'takeaway', 'tiffin')", name="ck_meal_service_mode"),
        CheckConstraint("(service_mode = 'tiffin' AND delivery_address IS NOT NULL AND length(delivery_address) > 0) OR "
                        "(service_mode <> 'tiffin' AND delivery_address IS NULL)", name="ck_meal_delivery_address"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    subscription_id: Mapped[int] = mapped_column(ForeignKey("subscriptions.id"), index=True)
    service_date: Mapped[date] = mapped_column(index=True)
    service_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    service_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    skip_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    service_mode: Mapped[str] = mapped_column(String(16), default="dine_in", server_default="dine_in")
    delivery_address: Mapped[str | None] = mapped_column(String(500))


class MealServiceOverride(Base):
    __tablename__ = "meal_service_overrides"
    __table_args__ = (
        CheckConstraint("service_mode IN ('dine_in', 'takeaway', 'tiffin')", name="ck_meal_override_mode"),
        CheckConstraint("(service_mode = 'tiffin' AND delivery_address IS NOT NULL) OR "
                        "(service_mode <> 'tiffin' AND delivery_address IS NULL)", name="ck_meal_override_address"),
    )
    subscription_id: Mapped[int] = mapped_column(ForeignKey("subscriptions.id", ondelete="CASCADE"), primary_key=True)
    service_date: Mapped[date] = mapped_column(primary_key=True)
    service_mode: Mapped[str] = mapped_column(String(16))
    delivery_address: Mapped[str | None] = mapped_column(String(500))


class CreditEntry(Base):
    __tablename__ = "credit_entries"
    __table_args__ = (
        UniqueConstraint("booking_id", "delta", name="uq_credit_booking_delta"),
        CheckConstraint(
            "(delta = -1 AND admin_id IS NULL AND reason IS NULL) OR "
            "(delta = 1 AND admin_id IS NOT NULL AND reason IS NOT NULL)",
            name="ck_credit_entry_kind",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("meal_bookings.id"), index=True)
    delta: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    reason: Mapped[str | None] = mapped_column(String(500))


class SkipRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    starts_on: date
    ends_on: date


class UndoSkipInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_date: date


class MealServiceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_date: date
    service_mode: ServiceMode


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=500)


def now_ist():
    return datetime.now(IST)


def aware(value):
    # SQLite test fixtures store timezone-naive UTC timestamps.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def service_times(day, versions=()):
    service, _, cutoff = service_window(day, versions)
    return service, cutoff


def days_between(start, end):
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def remaining_credits(db, subscription):
    if subscription.refund_approved_at is not None:
        return 0
    delta = db.scalar(select(func.coalesce(func.sum(CreditEntry.delta), 0))
                      .join(MealBooking).where(MealBooking.subscription_id == subscription.id))
    return subscription.credits + delta


def booking_entries(db, subscription_id):
    rows = db.scalars(select(MealBooking).where(MealBooking.subscription_id == subscription_id)
                      .order_by(MealBooking.service_date))
    return {row.service_date: row for row in rows}


def ledger_entries(db, subscription_id):
    rows = db.scalars(select(CreditEntry).join(MealBooking)
                      .where(MealBooking.subscription_id == subscription_id))
    entries = {}
    for row in rows:
        entries.setdefault(row.booking_id, {})[row.delta] = row
    return entries


def requestable(subscription, day, cutoff, now):
    return (subscription.refund_approved_at is None and subscription.starts_on <= day <= subscription.ends_on and
            day >= now.date() and subscription.confirmed_at is not None and
            aware(subscription.confirmed_at) <= cutoff and now <= cutoff)


def undoable_skip(subscription, booking, entries, remaining, now):
    if not booking or not booking.skip_requested_at or booking.closed_at or entries or remaining <= 0:
        return False
    cutoff = aware(booking.cutoff_at)
    return now < cutoff and requestable(subscription, booking.service_date, cutoff, now)


def reserve_restored_lunch(db, booking, remaining, now):
    if booking.service_date >= now.date() + timedelta(days=WINDOW):
        return False
    reservations = list(db.scalars(select(MealBooking).where(
        MealBooking.subscription_id == booking.subscription_id,
        MealBooking.skip_requested_at.is_(None), MealBooking.closed_at.is_(None),
        ~MealBooking.id.in_(select(CreditEntry.booking_id))).order_by(MealBooking.service_date.desc())))
    if len(reservations) < remaining:
        return True
    latest = reservations[0]
    if latest.service_date <= booking.service_date:
        return False
    # Return the later provisional slot to the rolling scheduler, preserving service overrides.
    db.delete(latest)
    return True


def make_booking(subscription_id, day, versions=(), *, service_mode="dine_in", delivery_address=None):
    service, finish, cutoff = service_window(day, versions)
    # Store UTC for consistency between PostgreSQL and disposable SQLite tests.
    return MealBooking(subscription_id=subscription_id, service_date=day,
                       service_at=service.astimezone(timezone.utc),
                       service_end_at=finish.astimezone(timezone.utc),
                       cutoff_at=cutoff.astimezone(timezone.utc), service_mode=service_mode,
                       delivery_address=delivery_address)


def service_overrides(db, subscription_id):
    return {row.service_date: row for row in db.scalars(select(MealServiceOverride).where(
        MealServiceOverride.subscription_id == subscription_id))}


def service_preference(subscription, override):
    if override:
        return override.service_mode, override.delivery_address
    return subscription.default_service_mode, subscription.default_delivery_address


def preferred_booking(subscription, day, versions, override):
    mode, address = service_preference(subscription, override)
    return make_booking(subscription.id, day, versions, service_mode=mode, delivery_address=address)


def day_status(booking, entries, now):
    if 1 in entries:
        return "reversed"
    if -1 in entries:
        return "charged"
    if booking.skip_requested_at:
        return "skipped"
    if booking.closed_at:
        return "unavailable"
    return "scheduled" if now <= aware(booking.cutoff_at) else "awaiting_charge"


def settle_and_schedule(db, subscription, now):
    """Caller holds the subscription row lock for all ledger and booking writes."""
    if subscription.refund_approved_at is not None:
        return
    bookings = booking_entries(db, subscription.id)
    ledger = ledger_entries(db, subscription.id)
    overrides = service_overrides(db, subscription.id)
    versions = timing_versions(db)
    remaining = subscription.credits + sum(sum(entries) for entries in ledger.values())
    utc_now = now.astimezone(timezone.utc)
    debits = []
    for booking in bookings.values():
        if (booking.skip_requested_at or booking.closed_at or ledger.get(booking.id)
                or now <= aware(booking.cutoff_at)):
            continue
        if remaining > 0 and aware(subscription.confirmed_at) <= aware(booking.cutoff_at):
            entry = CreditEntry(booking_id=booking.id, delta=-1, created_at=utc_now)
            db.add(entry)
            debits.append((booking, entry))
            remaining -= 1
        else:
            booking.closed_at = utc_now
    # Only materialize prospective meals. Existing bookings survive worker interruptions.
    reserved = sum(not booking.skip_requested_at and not booking.closed_at and
                   not ledger.get(booking.id) and now <= aware(booking.cutoff_at)
                   for booking in bookings.values())
    for day in days_between(max(subscription.starts_on, now.date()),
                            min(subscription.ends_on, now.date() + timedelta(days=WINDOW - 1))):
        if remaining <= reserved:
            break
        if day not in bookings and requestable(subscription, day, service_times(day, versions)[1], now):
            db.add(preferred_booking(subscription, day, versions, overrides.get(day)))
            reserved += 1
    if debits:
        db.flush()
        from .notifications import credit_notice
        for booking, entry in debits:
            credit_notice(db, subscription, booking, entry)


def scheduler_tick():
    today = now_ist().date()
    with Session(engine) as db:
        ids = list(db.scalars(select(Subscription.id).where(
            Subscription.confirmed_at.is_not(None),
            Subscription.refund_approved_at.is_(None),
            Subscription.starts_on <= today + timedelta(days=WINDOW - 1),
            (Subscription.ends_on >= today) | Subscription.id.in_(
                select(MealBooking.subscription_id).where(
                    MealBooking.closed_at.is_(None), MealBooking.skip_requested_at.is_(None),
                    ~MealBooking.id.in_(select(CreditEntry.booking_id))
                )
            ))))
    for subscription_id in ids:
        with Session(engine) as db:
            lock_timings(db)
            subscription = db.scalar(select(Subscription).where(
                Subscription.id == subscription_id).with_for_update())
            if subscription and subscription.confirmed_at and subscription.refund_approved_at is None:
                now = now_ist()
                settle_and_schedule(db, subscription, now)
                db.flush()
                from .notifications import service_alerts
                service_alerts(db, subscription, now)
                db.commit()


def calendar_details(db, subscription, now):
    from .staff import attendance_for, customer_task_state
    lock_timings(db)
    versions = timing_versions(db)
    bookings = booking_entries(db, subscription.id)
    ledger = ledger_entries(db, subscription.id)
    overrides = service_overrides(db, subscription.id)
    remaining = subscription.credits + sum(sum(entries) for entries in ledger.values())
    if subscription.refund_approved_at is not None:
        remaining = 0
    days = []
    for day in days_between(subscription.starts_on, subscription.ends_on):
        booking = bookings.get(day)
        if booking:
            service, cutoff = aware(booking.service_at), aware(booking.cutoff_at)
            finish = aware(booking.service_end_at) if booking.service_end_at else None
        else:
            service, finish, cutoff = service_window(day, versions)
        entries = ledger.get(booking.id, {}) if booking else {}
        can_skip = requestable(subscription, day, cutoff, now) and not entries and not (
            booking and (booking.skip_requested_at or booking.closed_at))
        status = day_status(booking, entries, now) if booking else (
            "available" if requestable(subscription, day, cutoff, now) else "unavailable")
        if subscription.refund_approved_at is not None and not entries and status != "skipped":
            status = "unavailable"
        if status == "available" and remaining <= 0:
            status, can_skip = "unavailable", False
        attendance = attendance_for(db, booking.id) if booking else None
        mode, address = (booking.service_mode, booking.delivery_address) if booking else service_preference(subscription, overrides.get(day))
        days.append({"date": day, "status": status, "can_skip": can_skip,
                     "can_undo_skip": undoable_skip(subscription, booking, entries, remaining, now),
                     "can_change_service": can_skip and remaining > 0,
                     "booking_reference": f"MN-{booking.id}" if booking else None,
                     "service_mode": mode, "delivery_address": address,
                     "attendance_verified_at": aware(attendance.verified_at) if attendance else None,
                     **(customer_task_state(db, "booking", booking.id) if booking else {}),
                     "service_at": service, "service_end_at": finish, "cutoff_at": cutoff,
                     "skip_requested_at": aware(booking.skip_requested_at) if booking and booking.skip_requested_at else None,
                     "charged_at": aware(entries[-1].created_at) if -1 in entries else None,
                     "reversed_at": aware(entries[1].created_at) if 1 in entries else None})
    return dict(describe(subscription, now.date()), remaining_credits=remaining, days=days)


@router.get("/customer/calendar")
def calendar(account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    now = now_ist()
    lock_timings(db)
    start, end = timing_for(now.date(), timing_versions(db))
    rows = db.scalars(select(Subscription).where(Subscription.customer_id == account.id,
                      Subscription.confirmed_at.is_not(None)).order_by(Subscription.starts_on.desc()))
    return {"customer": {"id": account.id, "full_name": account.full_name}, "today": now.date(),
            "window_days": WINDOW, "service_time": start, "service_end": end, "cutoff_hours": CUTOFF_HOURS,
            "delivery": delivery_profile(db, account),
            "subscriptions": [calendar_details(db, row, now) for row in rows]}


@router.post("/customer/calendar/{subscription_id}/service", dependencies=[Depends(allow_write)])
def change_service(subscription_id: int, data: MealServiceInput, account: Customer = Depends(customer_account),
                   db: Session = Depends(database_session)):
    # Snapshot the current profile under its lock, then serialize against timing and booking changes.
    db.refresh(account, with_for_update={"read": True})
    if not account.is_active or account.role != "customer":
        raise HTTPException(403, "Customer access required.")
    lock_timings(db)
    subscription = db.scalar(select(Subscription).where(
        Subscription.id == subscription_id, Subscription.customer_id == account.id).with_for_update())
    if not subscription or not subscription.confirmed_at:
        raise HTTPException(404, "Confirmed subscription not found.")
    if subscription.refund_approved_at is not None:
        raise HTTPException(409, "This subscription is on refund hold or has been refunded.")
    day = data.service_date
    if not subscription.starts_on <= day <= subscription.ends_on:
        raise HTTPException(422, "Choose a meal within your subscription validity.")
    booking = db.scalar(select(MealBooking).where(MealBooking.subscription_id == subscription.id,
                                                 MealBooking.service_date == day))
    cutoff = aware(booking.cutoff_at) if booking else service_times(day, timing_versions(db))[1]
    if (not requestable(subscription, day, cutoff, now_ist()) or
            (booking and (booking.skip_requested_at or booking.closed_at or
                          db.scalar(select(CreditEntry.id).where(CreditEntry.booking_id == booking.id).limit(1))))):
        raise HTTPException(409, "Service preference is locked after the meal cutoff or skip.")
    if remaining_credits(db, subscription) <= 0:
        raise HTTPException(409, "No credits remain.")
    address, _ = select_delivery(db, account, data.service_mode)
    override = db.get(MealServiceOverride, (subscription.id, day))
    if override is None:
        override = MealServiceOverride(subscription_id=subscription.id, service_date=day)
        db.add(override)
    override.service_mode, override.delivery_address = data.service_mode, address
    if booking:
        booking.service_mode, booking.delivery_address = data.service_mode, address
    db.commit()
    return {"date": day, "service_mode": data.service_mode, "delivery_address": address}


@router.post("/customer/calendar/{subscription_id}/skip", dependencies=[Depends(allow_write)])
def skip(subscription_id: int, data: SkipRange, account: Customer = Depends(customer_account),
         db: Session = Depends(database_session)):
    lock_timings(db)
    subscription = db.scalar(select(Subscription).where(
        Subscription.id == subscription_id, Subscription.customer_id == account.id).with_for_update())
    if not subscription or not subscription.confirmed_at:
        raise HTTPException(404, "Confirmed subscription not found.")
    if subscription.refund_approved_at is not None:
        raise HTTPException(409, "This subscription is on refund hold or has been refunded.")
    if not subscription.starts_on <= data.starts_on <= data.ends_on <= subscription.ends_on:
        raise HTTPException(422, "Choose a range within your subscription validity.")
    now = now_ist()
    bookings = booking_entries(db, subscription.id)
    ledger = ledger_entries(db, subscription.id)
    overrides = service_overrides(db, subscription.id)
    versions = timing_versions(db)
    changed = []
    for day in days_between(data.starts_on, data.ends_on):
        booking = bookings.get(day)
        if booking and booking.skip_requested_at and not ledger.get(booking.id):
            continue
        cutoff = aware(booking.cutoff_at) if booking else service_times(day, versions)[1]
        if (not requestable(subscription, day, cutoff, now) or
                (booking and (booking.closed_at or ledger.get(booking.id)))):
            raise HTTPException(409, f"Skip is unavailable for {day.isoformat()}.")
        if remaining_credits(db, subscription) <= 0:
            raise HTTPException(409, "No credits remain.")
        if not booking:
            booking = preferred_booking(subscription, day, versions, overrides.get(day))
            db.add(booking)
        booking.skip_requested_at = now.astimezone(timezone.utc)
        changed.append(booking)
    db.flush()
    from .notifications import skip_notice
    for booking in changed:
        skip_notice(db, subscription, booking)
    db.commit()
    return {"skipped": len(changed)}


@router.post("/customer/calendar/{subscription_id}/skip/undo", dependencies=[Depends(allow_write)])
def undo_skip(subscription_id: int, data: UndoSkipInput, account: Customer = Depends(customer_account),
              db: Session = Depends(database_session)):
    lock_timings(db)
    subscription = db.scalar(select(Subscription).where(
        Subscription.id == subscription_id, Subscription.customer_id == account.id).with_for_update())
    if not subscription or not subscription.confirmed_at:
        raise HTTPException(404, "Confirmed subscription not found.")
    if not subscription.starts_on <= data.service_date <= subscription.ends_on:
        raise HTTPException(422, "Choose a meal within your subscription validity.")
    booking = db.scalar(select(MealBooking).where(MealBooking.subscription_id == subscription.id,
                                                 MealBooking.service_date == data.service_date))
    if not booking or not booking.skip_requested_at:
        return {"restored": False}
    now = now_ist()
    entry = db.scalar(select(CreditEntry.id).where(CreditEntry.booking_id == booking.id).limit(1))
    balance = remaining_credits(db, subscription)
    if not undoable_skip(subscription, booking, entry, balance, now):
        if now >= aware(booking.cutoff_at):
            raise HTTPException(409, "The deadline to undo this skip has passed.")
        raise HTTPException(409, "This lunch is unavailable for restoration.")

    from .notifications import skip_restored_notice
    skip_restored_notice(db, subscription, booking, now)
    if reserve_restored_lunch(db, booking, balance, now):
        booking.skip_requested_at = None
    else:
        # Return the date to its available state until the rolling scheduler can reserve it.
        db.delete(booking)
    db.commit()
    return {"restored": True}


def correction_allowed(subscription, booking, entries, now):
    return (subscription.confirmed_at is not None and
            subscription.starts_on <= booking.service_date <= now.date() <= subscription.ends_on and
            aware(subscription.confirmed_at) <= aware(booking.cutoff_at) and
            -1 in entries and 1 not in entries and booking.skip_requested_at is not None and
            aware(booking.skip_requested_at) <= aware(booking.cutoff_at))


@router.get("/admin/scheduling")
def admin_scheduling(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    now = now_ist()
    lock_timings(db)
    start, end = timing_for(now.date(), timing_versions(db))
    rows = db.execute(select(MealBooking, Subscription, Customer.full_name)
                      .select_from(MealBooking).join(Subscription, MealBooking.subscription_id == Subscription.id)
                      .join(Customer, Customer.id == Subscription.customer_id)
                      .where(MealBooking.service_date >= now.date() - timedelta(days=60),
                             MealBooking.service_date <= now.date() + timedelta(days=60))
                      .order_by(MealBooking.service_date, MealBooking.id))
    result = []
    for booking, subscription, name in rows:
        entries = {entry.delta: entry for entry in db.scalars(
            select(CreditEntry).where(CreditEntry.booking_id == booking.id))}
        result.append({"id": booking.id, "customer_id": subscription.customer_id, "customer_name": name,
                       "date": booking.service_date, "cutoff_at": aware(booking.cutoff_at),
                       "status": day_status(booking, entries, now),
                       "skip_requested_at": aware(booking.skip_requested_at) if booking.skip_requested_at else None,
                       "remaining_credits": remaining_credits(db, subscription),
                       "correction_allowed": correction_allowed(subscription, booking, entries, now),
                       "correction_reason": entries[1].reason if 1 in entries else None})
    return {"admin": {"full_name": account.full_name}, "today": now.date(),
            "service_time": start, "service_end": end, "cutoff_hours": CUTOFF_HOURS, "window_days": WINDOW, "bookings": result}


@router.post("/admin/scheduling/{booking_id}/reverse", dependencies=[Depends(allow_write)])
def reverse(booking_id: int, data: Correction, account: Customer = Depends(admin_account),
            db: Session = Depends(database_session)):
    booking = db.get(MealBooking, booking_id)
    if not booking:
        raise HTTPException(404, "Meal booking not found.")
    subscription = db.scalar(select(Subscription).where(
        Subscription.id == booking.subscription_id).with_for_update())
    db.refresh(booking)
    entries = {entry.delta: entry for entry in db.scalars(
        select(CreditEntry).where(CreditEntry.booking_id == booking.id))}
    if 1 in entries:
        return {"reversed": True}
    if not correction_allowed(subscription, booking, entries, now_ist()):
        raise HTTPException(409, "A recorded on-time skip and an erroneous debit are required.")
    entry = CreditEntry(booking_id=booking.id, delta=1, created_at=now_ist().astimezone(timezone.utc),
                        admin_id=account.id, reason=data.reason)
    db.add(entry)
    db.flush()
    from .notifications import credit_notice
    credit_notice(db, subscription, booking, entry)
    db.commit()
    return {"reversed": True}


def dashboard_meals(db, subscription, now):
    details = calendar_details(db, subscription, now)
    upcoming = next((day for day in details["days"] if day["service_at"] > now and
                     day["status"] in ("scheduled", "awaiting_charge", "charged")), None)
    activity = [day for day in reversed(details["days"]) if day["status"] in ("skipped", "charged", "reversed")]
    today_meal = next((day for day in details["days"] if day["date"] == now.date()), None)
    return details["remaining_credits"], upcoming, activity[:5], today_meal
