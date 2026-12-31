"""Customer-owned in-app notifications derived from committed records."""
from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from .accounts import Customer, allow_write, database_session
from .database import Base
from .food import RegularOrder
from .meals import CreditEntry, MealBooking, aware, now_ist, remaining_credits
from .staff import KitchenTask, MealAttendance, service_mode
from .subscriptions import Subscription, customer_account
from .timings import lock_timings

router = APIRouter(prefix="/api/customer")


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("customer_id", "event_key", name="uq_notification_event"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    event_key: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def existing_keys(db, customer_id):
    return set(db.scalars(select(Notification.event_key).where(Notification.customer_id == customer_id)))


def emit(db, customer_id, key, kind, title, message, occurred_at, known=None, *, email=True):
    if known is not None and key in known:
        return
    insert = postgres_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    occurred_at = aware(occurred_at).astimezone(timezone.utc)
    notification_id = db.scalar(insert(Notification).values(
        customer_id=customer_id, event_key=key, kind=kind, title=title, message=message, created_at=occurred_at)
        .on_conflict_do_nothing(index_elements=["customer_id", "event_key"]).returning(Notification.id))
    if notification_id is not None and email:
        from .email_notifications import enqueue_notification
        enqueue_notification(db, notification_id, customer_id, occurred_at)
    if known is not None:
        known.add(key)


def service_alerts(db, subscription, now, known=None):
    """Persist each alert once; only materialized, eligible lunches receive reminders."""
    if not subscription.confirmed_at or subscription.refund_approved_at is not None or not subscription.starts_on <= now.date() <= subscription.ends_on:
        return
    key = f"sub:{subscription.id}"
    customer_id = subscription.customer_id
    if known is None:
        known = existing_keys(db, customer_id)
    activation = max(aware(subscription.confirmed_at), datetime.combine(subscription.starts_on, time.min, now.tzinfo))
    if activation <= now:
        emit(db, customer_id, f"{key}:activated", "plan", "Subscription activated",
             f"{subscription.plan_name} is active through {subscription.ends_on:%d %b %Y}.", activation, known)
    balance = remaining_credits(db, subscription)
    if balance <= 3:
        level = 0 if balance <= 0 else 1 if balance == 1 else 3
        title = "Meal credits exhausted" if level == 0 else "Low meal credits"
        emit(db, customer_id, f"{key}:credits:{level}", "plan", title,
             f"{subscription.plan_name}: {max(balance, 0)} lunch credits remaining.", now, known)
    days = (subscription.ends_on - now.date()).days
    if days <= 5:
        level = 0 if days == 0 else 5
        emit(db, customer_id, f"{key}:expiry:{level}", "plan", "Plan expiry reminder",
             f"{subscription.plan_name} is valid through {subscription.ends_on:%d %b %Y}.", now, known)
    if balance <= 0:
        return
    utc_now = now.astimezone(timezone.utc)
    candidates = db.scalars(select(MealBooking).where(
        MealBooking.subscription_id == subscription.id, MealBooking.skip_requested_at.is_(None),
        MealBooking.closed_at.is_(None), MealBooking.cutoff_at >= utc_now,
        MealBooking.cutoff_at <= utc_now + timedelta(hours=1),
        ~MealBooking.id.in_(select(CreditEntry.booking_id))))
    for booking in candidates:
        cutoff = aware(booking.cutoff_at).astimezone(now.tzinfo)
        if aware(subscription.confirmed_at) <= cutoff:
            emit(db, customer_id, f"booking:{booking.id}:reminder", "reminder", "1-hour pre-cutoff reminder",
                 f"Skip lunch for {booking.service_date:%d %b %Y} by {cutoff:%H:%M} IST to preserve your credit.", now, known)


def kitchen_notice(db, kind, record, subscription, task, known=None):
    customer_id = subscription.customer_id if kind == "booking" else record.customer_id
    reference = f"MN-{record.id}" if kind == "booking" else f"ORD-{record.id}"
    if task.handover_status:
        status = task.handover_status
        label = status.replace("_", " ").capitalize()
        emit(db, customer_id, f"{kind}:{record.id}:kitchen:{status}", "order", f"Lunch status · {reference}",
             f"{reference}: {label}.", task.handover_at or task.updated_at, known, email=False)
    elif task.status == "ready":
        ready_message = {
            "dine_in": "Your dine-in meal is prepared.",
            "takeaway": "Your meal is ready for pickup. Find your pickup code in Meal History.",
            "tiffin": "Your tiffin meal is prepared for delivery.",
        }[service_mode(kind, record)]
        emit(db, customer_id, f"{kind}:{record.id}:kitchen:ready", "order", f"Meal ready · {reference}",
             ready_message, task.updated_at, known, email=False)


def subscription_payment_notice(db, row, known=None):
    emit(db, row.customer_id, f"sub:{row.id}:confirmed", "plan", "Subscription payment confirmed",
         f"{row.plan_name}: {row.credits} lunch credits, {row.starts_on:%d %b} – {row.ends_on:%d %b %Y}.", row.confirmed_at, known)


def skip_notice(db, subscription, booking, known=None):
    requested_at = aware(booking.skip_requested_at).astimezone(timezone.utc)
    key = f"booking:{booking.id}:skip"
    first_notice_at = None
    if known is None or key in known:
        first_notice_at = db.scalar(select(Notification.created_at).where(
            Notification.customer_id == subscription.customer_id, Notification.event_key == key))
    if first_notice_at is not None:
        if aware(first_notice_at) == requested_at:
            return
        key = f"{key}:{requested_at.isoformat()}"
    emit(db, subscription.customer_id, key, "skip", "On-time cancellation confirmed",
         f"Lunch on {booking.service_date:%d %b %Y} skipped. Eligible skips preserve credits and keep plan expiry.",
         requested_at, known, email=first_notice_at is None)


def skip_restored_notice(db, subscription, booking, now):
    requested_at = aware(booking.skip_requested_at).astimezone(timezone.utc)
    emit(db, subscription.customer_id, f"booking:{booking.id}:undo-skip:{requested_at.isoformat()}",
         "skip", "Lunch skip undone", f"Lunch on {booking.service_date:%d %b %Y} is back on your meal calendar.", now, email=False)


def credit_notice(db, subscription, booking, entry, known=None):
    title = "Credit restored" if entry.delta == 1 else "Lunch credit used"
    emit(db, subscription.customer_id, f"credit:{entry.id}", "credit", title,
         f"{booking.service_date:%d %b %Y} · {abs(entry.delta)} lunch credit.", entry.created_at, known)


def regular_payment_notice(db, row, known=None):
    if row.cancelled_at:
        emit(db, row.customer_id, f"order:{row.id}:payment-review", "order", "Order payment requires review",
             f"A payment was captured for cancelled order ORD-{row.id}. Contact the mess administrator.", row.confirmed_at, known)
    else:
        emit(db, row.customer_id, f"order:{row.id}:confirmed", "order", "Regular order payment confirmed",
             f"ORD-{row.id} · {row.service_date:%d %b %Y}.", row.confirmed_at, known)


def attendance_notice(db, subscription, booking, row, known=None):
    emit(db, subscription.customer_id, f"booking:{booking.id}:attendance", "order", "Attendance verified",
         f"Your lunch attendance for MN-{booking.id} was verified.", row.verified_at, known, email=False)


def sync_customer(db, customer_id, now):
    """Catch up historical committed events, including purchases before this migration."""
    lock_timings(db)
    known = existing_keys(db, customer_id)
    since = now.astimezone(timezone.utc) - timedelta(days=90)
    subscriptions = list(db.scalars(select(Subscription).where(
        Subscription.customer_id == customer_id, Subscription.confirmed_at.is_not(None),
        (Subscription.confirmed_at >= since) | (Subscription.ends_on >= now.date()))))
    for row in subscriptions:
        subscription_payment_notice(db, row, known)
        service_alerts(db, row, now, known)

    bookings = db.execute(select(MealBooking, Subscription).join(Subscription).where(
        Subscription.customer_id == customer_id, MealBooking.skip_requested_at >= since,
        MealBooking.skip_requested_at <= MealBooking.cutoff_at))
    for booking, row in bookings:
        skip_notice(db, row, booking, known)
    credits = db.execute(select(CreditEntry, MealBooking, Subscription).join(MealBooking, CreditEntry.booking_id == MealBooking.id)
                         .join(Subscription, MealBooking.subscription_id == Subscription.id).where(
        Subscription.customer_id == customer_id, CreditEntry.created_at >= since))
    for entry, booking, subscription in credits:
        credit_notice(db, subscription, booking, entry, known)
    orders = db.scalars(select(RegularOrder).where(RegularOrder.customer_id == customer_id,
                                                 RegularOrder.confirmed_at >= since))
    for row in orders:
        regular_payment_notice(db, row, known)
    booking_tasks = db.execute(select(KitchenTask, MealBooking, Subscription).join(
        MealBooking, KitchenTask.booking_id == MealBooking.id).join(Subscription).where(
        Subscription.customer_id == customer_id, KitchenTask.updated_at >= since))
    for task, booking, row in booking_tasks:
        kitchen_notice(db, "booking", booking, row, task, known)
    order_tasks = db.execute(select(KitchenTask, RegularOrder).join(
        RegularOrder, KitchenTask.order_id == RegularOrder.id).where(
        RegularOrder.customer_id == customer_id, KitchenTask.updated_at >= since))
    for task, row in order_tasks:
        kitchen_notice(db, "order", row, None, task, known)
    attendance = db.execute(select(MealAttendance, MealBooking, Subscription).join(MealBooking, MealAttendance.booking_id == MealBooking.id)
                             .join(Subscription, MealBooking.subscription_id == Subscription.id).where(
        Subscription.customer_id == customer_id, MealAttendance.verified_at >= since))
    for row, booking, subscription in attendance:
        attendance_notice(db, subscription, booking, row, known)
    db.commit()


def feed(db, customer_id, limit=100):
    sync_customer(db, customer_id, now_ist())
    query = select(Notification).where(Notification.customer_id == customer_id)
    count = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.customer_id == customer_id, Notification.read_at.is_(None)))
    through_id = db.scalar(select(func.max(Notification.id)).where(Notification.customer_id == customer_id))
    rows = db.scalars(query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit))
    items = [{"id": row.id, "kind": row.kind, "title": row.title, "message": row.message,
              "created_at": aware(row.created_at), "read": row.read_at is not None} for row in rows]
    return {"notifications": items, "unread": count, "through_id": through_id or 0}


class ReadInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    through_id: int = Field(ge=0, le=2147483647)


@router.get("/notifications")
def notifications(account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    return dict(feed(db, account.id), customer={"id": account.id, "full_name": account.full_name})


@router.post("/notifications/read", dependencies=[Depends(allow_write)])
def mark_read(data: ReadInput, account: Customer = Depends(customer_account),
              db: Session = Depends(database_session)):
    db.execute(update(Notification).where(Notification.customer_id == account.id,
                                          Notification.id <= data.through_id, Notification.read_at.is_(None))
               .values(read_at=datetime.now(timezone.utc)))
    db.commit()
    return {"marked": True}
