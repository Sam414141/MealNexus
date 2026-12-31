"""Staff kitchen progress, attendance and handover over existing paid records."""
import hmac
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .accounts import (COOKIE, Customer, CustomerSession, Registration, allow_write, create_account,
                       current_account, database_session, normalize_mobile, token_digest)
from .database import Base
from .food import RegularOrder, menu_for, menu_items, order_lines
from .meals import CreditEntry, MealBooking, aware, now_ist
from .subscriptions import Subscription, admin_account, customer_account
from .timings import service_window, timing_for, timing_versions

router = APIRouter(prefix="/api")
Source = Literal["booking", "order"]
PREPARED_STATUSES = ("ready", "completed")


class KitchenTask(Base):
    __tablename__ = "kitchen_tasks"
    __table_args__ = (
        CheckConstraint("(booking_id IS NULL) <> (order_id IS NULL)", name="ck_kitchen_task_source"),
        CheckConstraint("status IN ('pending','preparing','ready','completed')", name="ck_kitchen_task_status"),
        CheckConstraint("handover_status IS NULL OR handover_status IN ('picked_up','dispatched','delivered','problem')",
                        name="ck_kitchen_handover_status"),
        UniqueConstraint("booking_id", name="uq_kitchen_booking"),
        UniqueConstraint("order_id", name="uq_kitchen_order"),
        UniqueConstraint("pickup_code", name="uq_kitchen_pickup"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("meal_bookings.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("regular_orders.id"))
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    pickup_code: Mapped[str | None] = mapped_column(String(32))
    handover_status: Mapped[str | None] = mapped_column(String(16))
    handover_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handover_by: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispatched_by: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    problem_reason: Mapped[str | None] = mapped_column(String(300))


class MealAttendance(Base):
    __tablename__ = "meal_attendance"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("meal_bookings.id"), unique=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AttendancePass(Base):
    __tablename__ = "attendance_passes"
    __table_args__ = (UniqueConstraint("digest", name="uq_attendance_pass_digest"),)
    booking_id: Mapped[int] = mapped_column(ForeignKey("meal_bookings.id", ondelete="CASCADE"), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    session_digest: Mapped[str] = mapped_column(ForeignKey("customer_sessions.digest", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class KitchenUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["ready"]


class KitchenBulkUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_date: date


class HandoverInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["pickup", "dispatch", "deliver", "problem"]
    pickup_code: str = Field(default="", max_length=32)
    reason: str = Field(default="", max_length=300)


class AttendanceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer: str = Field(min_length=1, max_length=120)
    booking_code: str = Field(pattern=r"(?i)^MN-[1-9][0-9]{0,9}$")
    service_date: date


class AttendanceQrInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr = Field(min_length=48, max_length=48)


def staff_account(account: Customer = Depends(current_account)):
    if account.role != "staff":
        raise HTTPException(403, "Staff access required.")
    return account


@router.get("/staff/profile")
def staff_profile(account: Customer = Depends(staff_account)):
    return {"staff": {"full_name": account.full_name}, "today": now_ist().date()}


@router.get("/admin/staff")
def staff_list(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    rows = db.scalars(select(Customer).where(Customer.is_staff.is_(True)).order_by(Customer.full_name))
    return {"admin": {"full_name": account.full_name},
            "staff": [{"id": row.id, "full_name": row.full_name, "email": row.email, "mobile": row.mobile} for row in rows]}


@router.post("/admin/staff", status_code=201, dependencies=[Depends(allow_write)])
def provision_staff(data: Registration, account: Customer = Depends(admin_account),
                    db: Session = Depends(database_session)):
    row = create_account(data, db, is_staff=True)
    return {"id": row.id, "full_name": row.full_name, "email": row.email, "mobile": row.mobile}


def task_for(db, kind, record_id):
    key = KitchenTask.booking_id if kind == "booking" else KitchenTask.order_id
    return db.scalar(select(KitchenTask).where(key == record_id))


def attendance_for(db, booking_id):
    return db.scalar(select(MealAttendance).where(MealAttendance.booking_id == booking_id))


def is_charged(db, booking, subscription, today):
    if (booking.service_date != today or booking.skip_requested_at or booking.closed_at or
            not subscription.confirmed_at or subscription.refund_approved_at is not None or
            not subscription.starts_on <= today <= subscription.ends_on):
        return False
    entries = {row.delta: row for row in db.scalars(select(CreditEntry).where(CreditEntry.booking_id == booking.id))}
    return -1 in entries and 1 not in entries


def locked_source(db, kind, record_id):
    """Use the same parent locks as the credit worker and payment confirmation."""
    if kind == "booking":
        booking = db.get(MealBooking, record_id)
        if not booking:
            raise HTTPException(404, "Meal booking not found.")
        subscription = db.scalar(select(Subscription).where(Subscription.id == booking.subscription_id)
                                 .with_for_update().execution_options(populate_existing=True))
        db.refresh(booking)
        return booking, subscription
    order = db.scalar(select(RegularOrder).where(RegularOrder.id == record_id)
                      .with_for_update().execution_options(populate_existing=True))
    if not order:
        raise HTTPException(404, "Regular order not found.")
    return order, None


def eligible_source(db, kind, record, subscription, today):
    if kind == "booking":
        return is_charged(db, record, subscription, today)
    return (record.service_date == today and record.confirmed_at is not None and record.cancelled_at is None
            and record.refund_approved_at is None)


def service_mode(kind, record):
    return record.service_mode if kind == "booking" else record.fulfillment


def record_task(db, kind, record_id, account):
    task = task_for(db, kind, record_id)
    if task is None:
        task = KitchenTask(booking_id=record_id if kind == "booking" else None,
                           order_id=record_id if kind == "order" else None, status="pending",
                           updated_at=datetime.now(timezone.utc), updated_by=account.id)
        db.add(task)
        db.flush()
    return task


def is_prepared(task):
    return task is not None and task.status in PREPARED_STATUSES


def task_state(task):
    return {"kitchen_status": task.status if task else "pending",
            "prepared": is_prepared(task),
            "handover_status": task.handover_status if task else None,
            "problem_reason": task.problem_reason if task else None}


def customer_task_state(db, kind, record_id):
    task = task_for(db, kind, record_id)
    return {"kitchen_status": task.status if task else None,
            "handover_status": task.handover_status if task else None,
            "pickup_code": task.pickup_code if task and task.status == "ready" else None}


def source_detail(db, kind, record, customer, lunch_items):
    task = task_for(db, kind, record.id)
    mode = service_mode(kind, record)
    items = lunch_items if kind == "booking" else [
        f"{line['quantity']} × {line['name']}" for line in order_lines(db, record)]
    result = {"kind": kind, "id": record.id, "reference": f"{'MN' if kind == 'booking' else 'ORD'}-{record.id}",
              "customer_name": customer.full_name, "service_mode": mode, "items": items,
              "instructions": record.instructions if kind == "order" else "",
              "delivery_address": record.delivery_address if kind == "booking" and mode == "tiffin" else None,
              **task_state(task)}
    if kind == "order":
        result["total_rupees"] = record.total_rupees
    return result


def confirmed_kitchen_sources(db, today, *, unprepared_only=False):
    bookings = (select(MealBooking, Subscription, Customer)
                .select_from(MealBooking).join(Subscription).join(Customer, Customer.id == Subscription.customer_id)
                .where(MealBooking.service_date == today).order_by(MealBooking.id))
    orders = (select(RegularOrder, Customer).join(Customer, Customer.id == RegularOrder.customer_id)
              .where(RegularOrder.service_date == today, RegularOrder.confirmed_at.is_not(None),
                     RegularOrder.cancelled_at.is_(None), RegularOrder.refund_approved_at.is_(None))
              .order_by(RegularOrder.id))
    if unprepared_only:
        bookings = bookings.where(~select(KitchenTask.id).where(
            KitchenTask.booking_id == MealBooking.id, KitchenTask.status.in_(PREPARED_STATUSES)).exists())
        orders = orders.where(~select(KitchenTask.id).where(
            KitchenTask.order_id == RegularOrder.id, KitchenTask.status.in_(PREPARED_STATUSES)).exists())
    for booking, subscription, customer in db.execute(bookings):
        if is_charged(db, booking, subscription, today):
            yield "booking", booking, subscription, customer
    for order, customer in db.execute(orders):
        yield "order", order, None, customer


@router.get("/staff/queue")
def kitchen_queue(account: Customer = Depends(staff_account), db: Session = Depends(database_session)):
    today = now_ist().date()
    versions = timing_versions(db)
    start, end = timing_for(today, versions)
    _, _, cutoff = service_window(today, versions)
    menu = menu_for(db, today)
    lunch_items = [item["name"] for item in menu_items(db, menu) if item["available"] and item["subscription_lunch"]]
    records = [source_detail(db, kind, record, customer, lunch_items)
               for kind, record, _, customer in confirmed_kitchen_sources(db, today)]
    forecast = list(db.scalars(select(MealBooking).join(Subscription).where(
        MealBooking.service_date == today + timedelta(days=1), MealBooking.skip_requested_at.is_(None),
        MealBooking.closed_at.is_(None), Subscription.confirmed_at.is_not(None), Subscription.refund_approved_at.is_(None),
        ~MealBooking.id.in_(select(CreditEntry.booking_id).where(CreditEntry.delta == 1)))))
    return {"staff": {"full_name": account.full_name}, "today": today, "menu_available": bool(lunch_items),
            "orders": records, "tomorrow_forecast": len(forecast),
            "service_time": start, "service_end": end, "cutoff": cutoff.strftime("%H:%M")}


def prepare_kitchen_task(db, kind, record, subscription, account):
    task = record_task(db, kind, record.id, account)
    if is_prepared(task):
        return task, False
    task.status = "ready"
    task.updated_at, task.updated_by = datetime.now(timezone.utc), account.id
    if service_mode(kind, record) == "takeaway":
        task.pickup_code = "PK-" + secrets.token_hex(6).upper()
    from .notifications import kitchen_notice
    kitchen_notice(db, kind, record, subscription, task)
    return task, True


@router.post("/staff/kitchen/{kind}/{record_id}", dependencies=[Depends(allow_write)])
def update_kitchen(kind: Source, record_id: int, data: KitchenUpdate,
                   account: Customer = Depends(staff_account), db: Session = Depends(database_session)):
    record, subscription = locked_source(db, kind, record_id)
    if not eligible_source(db, kind, record, subscription, now_ist().date()):
        raise HTTPException(409, "A committed order for today is required.")
    task, _ = prepare_kitchen_task(db, kind, record, subscription, account)
    db.commit()
    return task_state(task)


@router.post("/staff/kitchen/ready", dependencies=[Depends(allow_write)])
def mark_all_kitchen_ready(data: KitchenBulkUpdate, account: Customer = Depends(staff_account),
                           db: Session = Depends(database_session)):
    today = now_ist().date()
    if data.service_date != today:
        raise HTTPException(409, "Refresh the queue for today's meals.")
    # Bulk requests acquire the same parent locks in a consistent order.
    targets = sorted((kind, subscription.id if subscription else record.id, record.id)
                     for kind, record, subscription, _ in confirmed_kitchen_sources(db, today, unprepared_only=True))
    marked = 0
    for kind, _, record_id in targets:
        record, subscription = locked_source(db, kind, record_id)
        if eligible_source(db, kind, record, subscription, today):
            _, changed = prepare_kitchen_task(db, kind, record, subscription, account)
            marked += changed
    db.commit()
    return {"marked_ready": marked}


@router.post("/staff/attendance/verify", dependencies=[Depends(allow_write)])
def verify_attendance(data: AttendanceInput, account: Customer = Depends(staff_account),
                      db: Session = Depends(database_session)):
    booking_id = int(data.booking_code.split("-", 1)[1])
    if booking_id > 2147483647:
        return {"result": "not_found"}
    booking = db.get(MealBooking, booking_id)
    if not booking or booking.service_date != data.service_date:
        return {"result": "not_found"}
    booking, subscription = locked_source(db, "booking", booking_id)
    customer = db.get(Customer, subscription.customer_id)
    identity = data.customer.strip()
    phone = normalize_mobile(identity)
    if not (identity.casefold() == customer.full_name.casefold() or phone and phone == customer.mobile):
        return {"result": "not_found"}
    return record_attendance(db, booking, subscription, customer, account)


def record_attendance(db, booking, subscription, customer, staff):
    """The subscription lock is held by both manual and QR verification."""
    if booking.skip_requested_at:
        return {"result": "cancelled"}
    if not is_charged(db, booking, subscription, now_ist().date()) or booking.service_mode != "dine_in":
        return {"result": "ineligible"}
    existing = attendance_for(db, booking.id)
    result = {"reference": f"MN-{booking.id}", "customer_name": customer.full_name,
              "plan_name": subscription.plan_name, "service_date": booking.service_date}
    if existing:
        return dict(result, result="already_verified", verified_at=aware(existing.verified_at))
    row = MealAttendance(booking_id=booking.id, staff_id=staff.id, verified_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    from .notifications import attendance_notice
    attendance_notice(db, subscription, booking, row)
    db.commit()
    return dict(result, result="verified", verified_at=aware(row.verified_at))


@router.post("/customer/attendance/{booking_id}/qr", dependencies=[Depends(allow_write)])
def issue_attendance_qr(booking_id: int, request: Request, account: Customer = Depends(customer_account),
                        db: Session = Depends(database_session)):
    if not 1 <= booking_id <= 2147483647:
        raise HTTPException(404, "Meal booking not found.")
    booking = db.get(MealBooking, booking_id)
    if not booking:
        raise HTTPException(404, "Meal booking not found.")
    subscription = db.scalar(select(Subscription).where(Subscription.id == booking.subscription_id,
                             Subscription.customer_id == account.id).with_for_update())
    if not subscription:
        raise HTTPException(404, "Meal booking not found.")
    db.refresh(booking)
    if not is_charged(db, booking, subscription, now_ist().date()) or booking.service_mode != "dine_in":
        raise HTTPException(409, "Attendance QR is available for today's charged dine-in meal.")
    if attendance_for(db, booking.id):
        raise HTTPException(409, "Attendance is already verified.")
    now = datetime.now(timezone.utc)
    session = db.scalar(select(CustomerSession).where(
        CustomerSession.digest == token_digest(request.cookies.get(COOKIE, "")),
        CustomerSession.customer_id == account.id, CustomerSession.expires_at > now).with_for_update(read=True))
    if not session:
        raise HTTPException(401, "Please sign in.")
    token = "MNQR-" + secrets.token_urlsafe(32)
    expires_at = min(now + timedelta(minutes=2), aware(session.expires_at))
    attendance_pass = db.get(AttendancePass, booking.id)
    if attendance_pass is None:
        attendance_pass = AttendancePass(booking_id=booking.id)
        db.add(attendance_pass)
    attendance_pass.digest = token_digest(token)
    attendance_pass.session_digest = session.digest
    attendance_pass.expires_at = expires_at
    db.commit()
    return {"token": token, "expires_at": expires_at, "reference": f"MN-{booking.id}"}


@router.post("/staff/attendance/qr", dependencies=[Depends(allow_write)])
def verify_attendance_qr(data: AttendanceQrInput, account: Customer = Depends(staff_account),
                         db: Session = Depends(database_session)):
    token = data.token.get_secret_value()
    invalid = {"result": "invalid_qr"}
    if not re.fullmatch(r"MNQR-[A-Za-z0-9_-]{43}", token):
        return invalid
    digest = token_digest(token)
    attendance_pass = db.scalar(select(AttendancePass).where(AttendancePass.digest == digest))
    if not attendance_pass:
        return invalid
    booking, subscription = locked_source(db, "booking", attendance_pass.booking_id)
    # Re-read after the parent lock: a refresh, sign-out or competing scan may have intervened.
    attendance_pass = db.scalar(select(AttendancePass).where(AttendancePass.digest == digest)
                                .execution_options(populate_existing=True))
    now = datetime.now(timezone.utc)
    if not attendance_pass or aware(attendance_pass.expires_at) <= now:
        return invalid
    session = db.scalar(select(CustomerSession).where(CustomerSession.digest == attendance_pass.session_digest,
        CustomerSession.customer_id == subscription.customer_id, CustomerSession.expires_at > now).with_for_update(read=True))
    customer = db.get(Customer, subscription.customer_id)
    if not session or not customer or not customer.is_active or customer.role != "customer":
        return invalid
    return record_attendance(db, booking, subscription, customer, account)


@router.post("/staff/handover/{kind}/{record_id}", dependencies=[Depends(allow_write)])
def handover(kind: Source, record_id: int, data: HandoverInput,
             account: Customer = Depends(staff_account), db: Session = Depends(database_session)):
    record, subscription = locked_source(db, kind, record_id)
    if not eligible_source(db, kind, record, subscription, now_ist().date()):
        raise HTTPException(409, "A committed order for today is required.")
    mode = service_mode(kind, record)
    task = task_for(db, kind, record_id)
    if not is_prepared(task):
        raise HTTPException(409, "Kitchen preparation must be ready first.")
    now = datetime.now(timezone.utc)
    if data.action == "pickup":
        if mode != "takeaway" or not task.pickup_code:
            raise HTTPException(409, "This meal is not a takeaway pickup.")
        if not hmac.compare_digest(task.pickup_code.encode(), data.pickup_code.upper().encode()):
            raise HTTPException(400, "Pickup code does not match.")
        if task.handover_status == "picked_up":
            return task_state(task)
        if task.status != "ready" or task.handover_status:
            raise HTTPException(409, "Pickup is unavailable.")
        task.handover_status = "picked_up"
        task.status = "completed"
    else:
        if mode != "tiffin":
            raise HTTPException(409, "This meal has no tiffin delivery assignment.")
        if data.action == "dispatch":
            if task.handover_status == "dispatched":
                return task_state(task)
            if task.status != "ready" or task.handover_status:
                raise HTTPException(409, "Only a packed tiffin can be dispatched.")
            task.handover_status = "dispatched"
            task.dispatched_at, task.dispatched_by = now, account.id
        elif data.action == "deliver":
            if task.handover_status == "delivered":
                return task_state(task)
            if task.handover_status != "dispatched":
                raise HTTPException(409, "Dispatch the tiffin before confirming delivery.")
            task.handover_status = "delivered"
            task.status = "completed"
        else:
            if not data.reason:
                raise HTTPException(422, "Record a reason for the delivery problem.")
            if task.handover_status == "problem":
                return task_state(task)
            if task.status != "ready" or task.handover_status not in (None, "dispatched"):
                raise HTTPException(409, "This delivery cannot be flagged.")
            task.handover_status = "problem"
            task.problem_reason = data.reason
    task.handover_at, task.handover_by = now, account.id
    task.updated_at, task.updated_by = now, account.id
    from .notifications import kitchen_notice
    kitchen_notice(db, kind, record, subscription, task)
    db.commit()
    return task_state(task)
