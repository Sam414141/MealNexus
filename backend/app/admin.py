"""Administrator controls and read-only summaries of recorded operations."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, cast, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .accounts import Customer, CustomerSession, allow_write, database_session, normalize_mobile
from .database import Base
from .delivery import DeliveryPincode, DeliveryPincodeInput
from .food import RegularOrder, ordering_open
from .meals import CreditEntry, IST, MealBooking, aware, correction_allowed, now_ist
from .staff import PREPARED_STATUSES, KitchenTask, MealAttendance
from .subscriptions import (MealPlan, Subscription, SubscriptionPaymentRequest, admin_account,
                            describe, local_today, plan_terms, payment_request_conflict)
from .timings import CUTOFF_HOURS, MealTiming, lock_timings, service_window, timing_for, timing_versions
from .timings import TimingProposal as TimingProposal

router = APIRouter(prefix="/api/admin")


def delivery_pincode_details(db, account):
    rows = db.scalars(select(DeliveryPincode).order_by(DeliveryPincode.pincode))
    return {"admin": admin_profile(account), "pincodes": [{"pincode": row.pincode, "enabled": row.enabled,
            "updated_at": aware(row.updated_at)} for row in rows]}


@router.get("/delivery-pincodes")
def delivery_pincodes(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    return delivery_pincode_details(db, account)


@router.post("/delivery-pincodes", dependencies=[Depends(allow_write)])
def save_delivery_pincode(data: DeliveryPincodeInput, account: Customer = Depends(admin_account),
                          db: Session = Depends(database_session)):
    row = db.get(DeliveryPincode, data.pincode, with_for_update=True)
    if not row:
        row = DeliveryPincode(pincode=data.pincode)
        db.add(row)
    row.enabled, row.updated_by, row.updated_at = data.enabled, account.id, datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "PIN code was updated concurrently. Refresh and try again.") from None
    return delivery_pincode_details(db, account)


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (CheckConstraint("quantity >= 0 AND reorder_level >= 0", name="ck_inventory_quantities"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    unit: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), index=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    delta: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    resulting_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    reason: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AccountEdit(Input):
    full_name: str = Field(min_length=1, max_length=120)
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    mobile: str | None = Field(default=None, max_length=24)


class AccountStatus(Input):
    active: bool


class PlanInput(Input):
    name: str = Field(min_length=1, max_length=64)
    price_rupees: int = Field(gt=0, le=1_000_000)
    credits: int = Field(gt=0, le=366)
    days: int = Field(gt=0, le=366)
    active: bool = True
    version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def valid_terms(self):
        if self.credits > self.days:
            raise ValueError("Credits cannot exceed calendar days.")
        return self


class PlanCreate(PlanInput):
    request_id: UUID | None = None


class StockInput(Input):
    quantity: Decimal = Field(ge=0, max_digits=12, decimal_places=3)
    reorder_level: Decimal = Field(ge=0, max_digits=12, decimal_places=3)
    reason: str = Field(min_length=1, max_length=300)


class IngredientInput(StockInput):
    name: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=20)


class StockEdit(StockInput):
    version: int = Field(ge=1)


class TimingInput(Input):
    starts_at: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    ends_at: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    effective_on: date

    @model_validator(mode="after")
    def valid_range(self):
        if self.starts_at < "03:00" or self.ends_at <= self.starts_at:
            raise ValueError("Lunch, its cutoff and reminder must fall on the same day, with the end after the start.")
        return self


def admin_profile(account):
    return {"full_name": account.full_name}


def account_details(row):
    return {"id": row.id, "full_name": row.full_name, "email": row.email,
            "mobile": row.mobile, "role": row.role, "active": row.is_active}


def editable_account(db, account_id):
    row = db.scalar(select(Customer).where(Customer.id == account_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Account not found.")
    if row.is_admin:
        raise HTTPException(403, "Administrator accounts are protected.")
    return row


def commit_unique(db, message):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, message) from None


@router.get("/users")
def users(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    rows = db.scalars(select(Customer).order_by(Customer.full_name, Customer.id))
    return {"admin": admin_profile(account), "users": [account_details(row) for row in rows]}


@router.post("/users/{account_id}", dependencies=[Depends(allow_write)])
def edit_account(account_id: int, data: AccountEdit, account: Customer = Depends(admin_account),
                 db: Session = Depends(database_session)):
    row = editable_account(db, account_id)
    mobile = normalize_mobile(data.mobile) if data.mobile else None
    if data.mobile and mobile is None:
        raise HTTPException(422, "Enter a valid Indian mobile number.")
    if row.email != data.email.lower():
        from .self_service import invalidate_resets
        invalidate_resets(db, row.id)
        from .email_notifications import revoke_email_preferences
        revoke_email_preferences(db, row, reset_verification=True)
    row.full_name, row.email, row.mobile = data.full_name, data.email.lower(), mobile
    commit_unique(db, "An account already uses this email or mobile number.")
    return account_details(row)


@router.post("/users/{account_id}/status", dependencies=[Depends(allow_write)])
def account_status(account_id: int, data: AccountStatus, account: Customer = Depends(admin_account),
                   db: Session = Depends(database_session)):
    row = editable_account(db, account_id)
    row.is_active = data.active
    if not data.active:
        from .self_service import invalidate_resets
        invalidate_resets(db, row.id)
        from .email_notifications import revoke_email_preferences
        revoke_email_preferences(db, row)
        db.execute(delete(CustomerSession).where(CustomerSession.customer_id == row.id))
    db.commit()
    return account_details(row)


def catalog_entry(row):
    return dict(plan_terms(row), key=row.key, active=row.active, version=row.version)


@router.get("/plans")
def admin_plans(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    today = local_today()
    plans = db.scalars(select(MealPlan).order_by(MealPlan.credits, MealPlan.key))
    subscriptions = db.execute(select(Subscription, Customer.full_name, Subscription.credits + balance_query()).join(
        Customer, Customer.id == Subscription.customer_id).order_by(Subscription.id.desc()))
    return {"admin": admin_profile(account), "plans": [catalog_entry(row) for row in plans],
            "subscriptions": [dict(describe(row, today), customer_name=name, remaining_credits=0 if row.refund_approved_at else balance)
                              for row, name, balance in subscriptions]}


@router.post("/plans", status_code=201, dependencies=[Depends(allow_write)])
def create_plan(data: PlanCreate, account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    key = (data.request_id or uuid4()).hex
    terms = data.model_dump(exclude={"version", "request_id"})
    row = MealPlan(key=key, **terms)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.get(MealPlan, key)
        if row is None or any(getattr(row, field) != value for field, value in terms.items()):
            raise HTTPException(409, "Plan creation request conflicts with an existing plan.") from None
    return catalog_entry(row)


@router.post("/plans/{key}", dependencies=[Depends(allow_write)])
def edit_plan(key: str, data: PlanInput, account: Customer = Depends(admin_account),
              db: Session = Depends(database_session)):
    row = db.scalar(select(MealPlan).where(MealPlan.key == key).with_for_update())
    if row is None:
        raise HTTPException(404, "Plan not found.")
    if row.version != data.version:
        raise HTTPException(409, "Plan changed. Reload before editing.")
    for field, value in data.model_dump(exclude={"version"}).items():
        setattr(row, field, value)
    row.version += 1
    db.commit()
    return catalog_entry(row)


def stock_details(row):
    return {"id": row.id, "name": row.name, "unit": row.unit, "quantity": row.quantity,
            "reorder_level": row.reorder_level, "low_stock": row.quantity <= row.reorder_level,
            "updated_at": aware(row.updated_at), "version": row.version}


def record_stock(db, row, data, account, previous):
    row.quantity = data.quantity
    row.reorder_level = data.reorder_level
    row.updated_at = datetime.now(timezone.utc)
    db.add(InventoryMovement(item_id=row.id, admin_id=account.id, delta=row.quantity - previous,
                             resulting_quantity=row.quantity, reorder_level=row.reorder_level,
                             reason=data.reason, created_at=row.updated_at))


@router.get("/inventory")
def inventory(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    rows = db.scalars(select(InventoryItem).order_by(InventoryItem.name))
    return {"admin": admin_profile(account), "items": [stock_details(row) for row in rows]}


@router.post("/inventory", status_code=201, dependencies=[Depends(allow_write)])
def create_stock(data: IngredientInput, account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    row = InventoryItem(name=data.name, unit=data.unit, quantity=data.quantity, reorder_level=data.reorder_level,
                        updated_at=datetime.now(timezone.utc))
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An ingredient with that name already exists.") from None
    record_stock(db, row, data, account, Decimal(0))
    db.commit()
    return stock_details(row)


@router.post("/inventory/{item_id}", dependencies=[Depends(allow_write)])
def edit_stock(item_id: int, data: StockEdit, account: Customer = Depends(admin_account),
               db: Session = Depends(database_session)):
    row = db.scalar(select(InventoryItem).where(InventoryItem.id == item_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Ingredient not found.")
    if row.version != data.version:
        raise HTTPException(409, "Stock changed. Reload before editing.")
    previous = row.quantity
    record_stock(db, row, data, account, previous)
    row.version += 1
    db.commit()
    return stock_details(row)


def timing_details(db, account):
    lock_timings(db)
    now = now_ist()
    versions = timing_versions(db)
    start, end = timing_for(now.date(), versions)
    _, _, cutoff = service_window(now.date(), versions)
    future = db.scalar(select(func.count()).select_from(MealBooking).where(
        MealBooking.service_date > now.date(), MealBooking.closed_at.is_(None)))
    return {"admin": admin_profile(account), "active_start": start, "active_end": end,
            "cutoff": cutoff.strftime("%H:%M"), "cutoff_hours": CUTOFF_HOURS,
            "earliest_effective_on": now.date() + timedelta(days=1), "future_bookings": future,
            "scheduled": [{"effective_on": row.effective_on, "starts_at": row.starts_at, "ends_at": row.ends_at}
                          for row in reversed(versions) if row.effective_on > now.date()]}


@router.get("/timings")
def timings(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    return timing_details(db, account)


@router.post("/timings", dependencies=[Depends(allow_write)])
def schedule_timings(data: TimingInput, account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    from .notifications import Notification
    lock_timings(db, exclusive=True)
    now = now_ist()
    effective_on = data.effective_on
    if effective_on <= now.date():
        raise HTTPException(422, "Choose tomorrow or a later effective date.")
    versions = timing_versions(db)
    next_date = min((row.effective_on for row in versions if row.effective_on > effective_on), default=None)
    conditions = [MealBooking.service_date >= effective_on]
    if next_date:
        conditions.append(MealBooking.service_date < next_date)
    bookings = list(db.scalars(select(MealBooking).where(*conditions)))
    if any(booking.closed_at or aware(booking.cutoff_at) <= now for booking in bookings) or db.scalar(
            select(CreditEntry.id).join(MealBooking).where(*conditions).limit(1)) is not None:
        raise HTTPException(409, "The schedule affects a closed or charged booking. Choose a later effective date.")
    reminder_key = "booking:" + cast(MealBooking.id, String) + ":reminder"
    if db.scalar(select(Notification.id).join(MealBooking, Notification.event_key == reminder_key)
                 .where(*conditions).limit(1)) is not None:
        raise HTTPException(409, "Customers have already received a cutoff reminder for an affected date. Choose a later date.")

    row = db.get(MealTiming, effective_on)
    if row is None:
        row = MealTiming(effective_on=effective_on)
        db.add(row)
    row.starts_at, row.ends_at = data.starts_at, data.ends_at
    row.updated_by, row.updated_at = account.id, now.astimezone(timezone.utc)
    for booking in bookings:
        start, end, cutoff = service_window(booking.service_date, [row])
        booking.service_at = start.astimezone(timezone.utc)
        booking.service_end_at = end.astimezone(timezone.utc)
        booking.cutoff_at = cutoff.astimezone(timezone.utc)
    db.commit()
    return timing_details(db, account)


def month_bounds(month: date):
    start = month.replace(day=1)
    if start.year >= 9999:
        raise HTTPException(422, "Choose a valid report month.")
    finish = (start + timedelta(days=32)).replace(day=1)
    return start, finish


def timestamp_bounds(start, finish):
    return tuple(datetime.combine(day, time.min, IST).astimezone(timezone.utc) for day in (start, finish))


def received_total(db, model, amount, start, finish):
    return db.scalar(select(func.coalesce(func.sum(amount), 0)).where(model.confirmed_at >= start,
                                                                     model.confirmed_at < finish))


def charged_bookings():
    return select(CreditEntry.booking_id).where(CreditEntry.delta == -1,
        ~CreditEntry.booking_id.in_(select(CreditEntry.booking_id).where(CreditEntry.delta == 1)))


def balance_query():
    return select(func.coalesce(func.sum(CreditEntry.delta), 0)).join(MealBooking).where(
        MealBooking.subscription_id == Subscription.id).correlate(Subscription).scalar_subquery()


def plan_counts(db, today):
    query = select(Subscription).where(Subscription.confirmed_at.is_not(None),
                                      Subscription.refund_approved_at.is_(None),
                                      Subscription.starts_on <= today, Subscription.ends_on >= today)
    active = db.scalar(select(func.count()).select_from(query.where(Subscription.credits + balance_query() > 0).subquery()))
    exhausted = db.scalar(select(func.count()).select_from(query.where(Subscription.credits + balance_query() <= 0).subquery()))
    return active, exhausted


def lunch_counts(db, start, finish):
    query = select(MealBooking.id).where(MealBooking.service_date >= start, MealBooking.service_date < finish,
                                         MealBooking.id.in_(charged_bookings()))
    charged = db.scalar(select(func.count()).select_from(query.subquery()))
    attended = db.scalar(select(func.count()).select_from(MealAttendance).where(MealAttendance.booking_id.in_(query)))
    return charged, attended


@router.get("/reports")
def reports(month: date | None = None, account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    from .refunds import RefundRequest
    today = local_today()
    start, finish = month_bounds(month or today)
    paid_start, paid_finish = timestamp_bounds(start, finish)
    subscription = received_total(db, Subscription, Subscription.price_rupees, paid_start, paid_finish)
    regular = received_total(db, RegularOrder, RegularOrder.total_rupees, paid_start, paid_finish)
    def refund_total(source):
        return db.scalar(select(func.coalesce(func.sum(RefundRequest.amount_rupees), 0)).where(
            source.is_not(None), RefundRequest.settled_at >= paid_start, RefundRequest.settled_at < paid_finish))
    subscription_refunds = refund_total(RefundRequest.subscription_id)
    regular_refunds = refund_total(RefundRequest.order_id)
    payment_review_refunds = refund_total(RefundRequest.payment_request_id)
    charged, attended = lunch_counts(db, start, finish)
    # Plan counts are current balances, while payments and lunches use the selected month.
    active, exhausted = plan_counts(db, today)
    weeks = []
    for offset in range(0, (finish - start).days, 7):
        week_start = start + timedelta(days=offset)
        week_end = min(finish, week_start + timedelta(days=7))
        weekly_charged, weekly_attended = lunch_counts(db, week_start, week_end)
        weeks.append({"start": week_start, "end": week_end - timedelta(days=1),
                      "charged": weekly_charged, "attended": weekly_attended})
    return {"admin": admin_profile(account), "month": start, "today": today,
            "subscription_revenue": subscription - subscription_refunds,
            "regular_revenue": regular - regular_refunds,
            "total_revenue": subscription + regular - subscription_refunds - regular_refunds,
            "gross_receipts": subscription + regular,
            "sales_refunds": subscription_refunds + regular_refunds,
            "payment_review_refunds": payment_review_refunds,
            "active_plans": active, "exhausted_plans": exhausted, "charged": charged, "attended": attended, "weeks": weeks}


@router.get("/transactions")
def transactions(month: date | None = None, account: Customer = Depends(admin_account),
                 db: Session = Depends(database_session)):
    today = local_today()
    start, finish = month_bounds(month or today)
    low, high = timestamp_bounds(start, finish)
    result = []
    regular_window_open = ordering_open(db, today)
    for model, amount, service, kind in ((Subscription, Subscription.price_rupees, Subscription.starts_on, "subscription"),
                                         (RegularOrder, RegularOrder.total_rupees, RegularOrder.service_date, "order")):
        rows = db.execute(select(model, Customer.full_name, amount, service).join(
            Customer, Customer.id == model.customer_id).where(
            ((model.confirmed_at >= low) & (model.confirmed_at < high)) |
            (model.confirmed_at.is_(None) & (service >= start) & (service < finish))))
        for row, name, total, service_date in rows:
            paid = aware(row.confirmed_at) if row.confirmed_at else None
            pending = service_date >= today if kind == "subscription" else service_date == today and regular_window_open
            status = "paid" if paid else "pending" if pending else "closed"
            if kind == "order" and row.cancelled_at:
                status = "review" if paid else "cancelled"
            if row.refunded_at:
                status = "refunded"
            elif row.refund_approved_at:
                status = "refund_pending"
            result.append({"id": row.id, "kind": kind, "customer_name": name,
                           "description": row.plan_name if kind == "subscription" else "Regular food order",
                           "amount": total, "payment_method": row.payment_method, "service_date": service_date,
                           "confirmed_at": paid, "status": status,
                           "can_confirm": status == "pending" and row.payment_method == "counter" and
                           (kind == "subscription" or service_date == today)})
    request = SubscriptionPaymentRequest
    rows = db.execute(select(request, Customer.full_name).join(Customer, Customer.id == request.customer_id).where(
        request.subscription_id.is_(None), ((request.paid_at >= low) & (request.paid_at < high)) |
        (request.paid_at.is_(None) & (request.starts_on >= start) & (request.starts_on < finish))))
    for row, name in rows:
        status = "refunded" if row.refunded_at else "review" if row.paid_at else "pending" if row.starts_on >= today else "closed"
        result.append({"id": row.id, "kind": "subscription_request", "customer_name": name,
                       "description": row.plan_name, "amount": row.price_rupees, "payment_method": row.payment_method,
                       "service_date": row.starts_on, "confirmed_at": aware(row.paid_at) if row.paid_at else None,
                       "status": status, "can_confirm": status == "pending" and row.payment_method == "counter" and
                       not payment_request_conflict(db, row, today)})
    result.sort(key=lambda row: (row["confirmed_at"].astimezone(IST).date() if row["confirmed_at"] else
                                 row["service_date"], row["kind"], row["id"]), reverse=True)
    return {"admin": admin_profile(account), "month": start, "transactions": result}


@router.get("/overview")
def overview(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    today = local_today()
    report = reports(today, account, db)
    customers = db.scalar(select(func.count()).select_from(Customer).where(
        Customer.is_admin.is_(False), Customer.is_staff.is_(False), Customer.is_active.is_(True)))
    charged, attended = lunch_counts(db, today, today + timedelta(days=1))
    scheduled = db.scalar(select(func.count()).select_from(MealBooking).where(
        MealBooking.service_date == today, MealBooking.skip_requested_at.is_(None), MealBooking.closed_at.is_(None),
        ~MealBooking.id.in_(select(CreditEntry.booking_id).where(CreditEntry.delta == 1))))
    pending_lunch = db.scalar(select(func.count()).select_from(MealBooking).where(
        MealBooking.service_date == today, MealBooking.id.in_(charged_bookings()),
        ~MealBooking.id.in_(select(KitchenTask.booking_id).where(KitchenTask.booking_id.is_not(None),
                                                               KitchenTask.status.in_(PREPARED_STATUSES)))))
    pending_orders = db.scalar(select(func.count()).select_from(RegularOrder).where(
        RegularOrder.service_date == today, RegularOrder.confirmed_at.is_not(None), RegularOrder.cancelled_at.is_(None),
        RegularOrder.refund_approved_at.is_(None),
        ~RegularOrder.id.in_(select(KitchenTask.order_id).where(KitchenTask.order_id.is_not(None),
                                                              KitchenTask.status.in_(PREPARED_STATUSES)))))
    low_stock = db.scalars(select(InventoryItem).where(InventoryItem.quantity <= InventoryItem.reorder_level)
                           .order_by(InventoryItem.name))
    pending_payments = db.scalar(select(func.count()).select_from(SubscriptionPaymentRequest).where(
        SubscriptionPaymentRequest.subscription_id.is_(None),
        SubscriptionPaymentRequest.paid_at.is_(None), SubscriptionPaymentRequest.starts_on >= today))
    candidates = db.execute(select(MealBooking, Subscription).join(Subscription).where(
        MealBooking.skip_requested_at.is_not(None), MealBooking.id.in_(charged_bookings()),
        Subscription.ends_on >= today, MealBooking.service_date <= today))
    now = datetime.now(IST)
    corrections = sum(correction_allowed(sub, booking, {-1: True}, now) for booking, sub in candidates)
    return {"admin": admin_profile(account), "today": today, "customers": customers, "active_plans": report["active_plans"],
            "scheduled": scheduled, "charged": charged, "attended": attended, "pending_kitchen": pending_lunch + pending_orders,
            "subscription_revenue": report["subscription_revenue"], "regular_revenue": report["regular_revenue"],
            "total_revenue": report["total_revenue"], "low_stock": [stock_details(row) for row in low_stock],
            "pending_subscriptions": pending_payments, "eligible_corrections": corrections}
