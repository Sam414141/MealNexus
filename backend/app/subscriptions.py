"""Prepaid lunch subscriptions with counter or Razorpay test payments."""
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .accounts import Customer, allow_write, current_account, database_session
from .database import Base
from .delivery import ServiceMode, delivery_profile, pincode_enabled, select_delivery
from . import razorpay_gateway as gateway


PLANS = {
    "starter": {"name": "Starter Lunch Plan", "price_rupees": 1350, "credits": 15, "days": 20},
    "standard": {"name": "Standard Lunch Plan", "price_rupees": 2400, "credits": 30, "days": 40},
    "extended": {"name": "Extended Lunch Plan", "price_rupees": 3375, "credits": 45, "days": 60},
}
router = APIRouter(prefix="/api")


class MealPlan(Base):
    __tablename__ = "meal_plans"
    __table_args__ = (
        CheckConstraint("price_rupees > 0 AND credits > 0 AND days >= credits", name="ck_meal_plan_terms"),
    )
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    price_rupees: Mapped[int]
    credits: Mapped[int]
    days: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True, server_default="true")
    version: Mapped[int] = mapped_column(default=1, server_default="1")


def plan_terms(plan):
    return {"name": plan.name, "price_rupees": plan.price_rupees,
            "credits": plan.credits, "days": plan.days}


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("razorpay_order_id", name="uq_subscriptions_razorpay_order"),
        UniqueConstraint("razorpay_payment_id", name="uq_subscriptions_razorpay_payment"),
        CheckConstraint("default_service_mode IN ('dine_in', 'takeaway', 'tiffin')", name="ck_subscriptions_service_mode"),
        CheckConstraint("(default_service_mode = 'tiffin' AND default_delivery_address IS NOT NULL AND default_delivery_pincode IS NOT NULL) OR "
                        "(default_service_mode <> 'tiffin' AND default_delivery_address IS NULL AND default_delivery_pincode IS NULL)", name="ck_subscriptions_delivery"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    plan_name: Mapped[str] = mapped_column(String(64))
    price_rupees: Mapped[int]
    credits: Mapped[int]
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    refund_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    payment_method: Mapped[str] = mapped_column(String(16), default="counter", server_default="counter")
    razorpay_order_id: Mapped[str | None] = mapped_column(String(96))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(96))
    default_service_mode: Mapped[str] = mapped_column(String(16), default="dine_in", server_default="dine_in")
    default_delivery_address: Mapped[str | None] = mapped_column(String(500))
    default_delivery_pincode: Mapped[str | None] = mapped_column(String(6))


class SubscriptionPaymentRequest(Base):
    __tablename__ = "subscription_payment_requests"
    __table_args__ = (
        UniqueConstraint("razorpay_order_id", name="uq_subscription_request_order"),
        UniqueConstraint("razorpay_payment_id", name="uq_subscription_request_payment"),
        UniqueConstraint("subscription_id", name="uq_subscription_request_subscription"),
        CheckConstraint("default_service_mode IN ('dine_in', 'takeaway', 'tiffin')", name="ck_subscription_requests_service_mode"),
        CheckConstraint("(default_service_mode = 'tiffin' AND default_delivery_address IS NOT NULL AND default_delivery_pincode IS NOT NULL) OR "
                        "(default_service_mode <> 'tiffin' AND default_delivery_address IS NULL AND default_delivery_pincode IS NULL)", name="ck_subscription_requests_delivery"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    plan_name: Mapped[str] = mapped_column(String(64))
    price_rupees: Mapped[int]
    credits: Mapped[int]
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    payment_method: Mapped[str] = mapped_column(String(16))
    razorpay_order_id: Mapped[str | None] = mapped_column(String(96))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(96))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    subscription_id: Mapped[int | None] = mapped_column(ForeignKey("subscriptions.id"))
    default_service_mode: Mapped[str] = mapped_column(String(16), default="dine_in", server_default="dine_in")
    default_delivery_address: Mapped[str | None] = mapped_column(String(500))
    default_delivery_pincode: Mapped[str | None] = mapped_column(String(6))


class Checkout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    expected_version: int | None = Field(default=None, ge=1)
    starts_on: date
    payment_method: Literal["counter", "razorpay"] = "counter"
    service_mode: ServiceMode = "dine_in"


class VerifyPayment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    razorpay_order_id: str = Field(pattern=r"^order_[A-Za-z0-9]{1,80}$")
    razorpay_payment_id: str = Field(pattern=r"^pay_[A-Za-z0-9]{1,80}$")
    razorpay_signature: str = Field(pattern=r"^[0-9a-f]{64}$")


def local_today():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def describe(row, today):
    if row.refunded_at:
        status = "refunded"
    elif row.refund_approved_at:
        status = "refund_pending"
    elif row.ends_on < today:
        status = "expired"
    elif row.starts_on > today:
        status = "scheduled"
    else:
        status = "active"
    return {"id": row.id, "plan_name": row.plan_name, "price_rupees": row.price_rupees,
            "credits": row.credits, "starts_on": row.starts_on, "ends_on": row.ends_on,
            "status": status, "confirmed_at": row.confirmed_at, "payment_method": row.payment_method,
            "default_service_mode": row.default_service_mode, "default_delivery_address": row.default_delivery_address}


def describe_request(row, today, db):
    if row.subscription_id is not None:
        return dict(describe(db.get(Subscription, row.subscription_id), today), payment_request_id=row.id)
    status = "refunded" if row.refunded_at else "payment_review" if row.paid_at else "pending_payment" if row.starts_on >= today else "payment_window_closed"
    return {"id": row.id, "payment_request_id": row.id, "plan_name": row.plan_name,
            "price_rupees": row.price_rupees, "credits": row.credits, "starts_on": row.starts_on,
            "ends_on": row.ends_on, "status": status, "confirmed_at": None,
            "paid_at": row.paid_at, "payment_method": row.payment_method,
            "default_service_mode": row.default_service_mode, "default_delivery_address": row.default_delivery_address}


def lock_customer(db, customer_id):
    db.execute(select(Customer.id).where(Customer.id == customer_id).with_for_update())


def purchase_conflict(db, customer_id, starts_on, ends_on, today):
    active = db.scalar(select(Subscription.id).where(Subscription.customer_id == customer_id,
        Subscription.starts_on <= today, Subscription.ends_on >= today, Subscription.refunded_at.is_(None)).limit(1))
    if active is not None:
        return "You already have an active subscription. Purchase another after it expires."
    overlap = db.scalar(select(Subscription.id).where(Subscription.customer_id == customer_id,
        Subscription.starts_on <= ends_on, Subscription.ends_on >= starts_on, Subscription.refunded_at.is_(None)).limit(1))
    if overlap is not None:
        return "Those dates overlap a confirmed subscription."
    return None


def payment_request_conflict(db, row, today, *, lock=False):
    conflict = purchase_conflict(db, row.customer_id, row.starts_on, row.ends_on, today)
    if conflict:
        return conflict
    if row.default_service_mode == "tiffin" and not pincode_enabled(db, row.default_delivery_pincode, lock=lock):
        return "The delivery PIN code is no longer eligible. Choose a new service preference before payment."
    return None


def customer_account(account: Customer = Depends(current_account)):
    if account.role != "customer":
        raise HTTPException(403, "Customer access required.")
    return account


def admin_account(account: Customer = Depends(current_account)):
    if not account.is_admin:
        raise HTTPException(403, "Administrator access required.")
    return account


@router.get("/customer/plans")
def plans(account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    today = local_today()
    rows = list(db.scalars(select(Subscription).where(Subscription.customer_id == account.id)
                      .order_by(Subscription.starts_on.desc(), Subscription.id.desc())))
    requests = db.scalars(select(SubscriptionPaymentRequest).where(
        SubscriptionPaymentRequest.customer_id == account.id, SubscriptionPaymentRequest.subscription_id.is_(None))
        .order_by(SubscriptionPaymentRequest.id.desc()))
    return {
        "customer": {"id": account.id, "full_name": account.full_name},
        "today": today,
        "plans": {row.key: dict(plan_terms(row), version=row.version) for row in db.scalars(
            select(MealPlan).where(MealPlan.active.is_(True)).order_by(MealPlan.credits, MealPlan.key))},
        "razorpay_available": gateway.available(),
        "delivery": delivery_profile(db, account),
        "subscriptions": [describe(row, today) for row in rows],
        "payment_requests": [describe_request(row, today, db) for row in requests],
    }


@router.post("/customer/subscriptions", status_code=201, dependencies=[Depends(allow_write)])
def checkout(data: Checkout, account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    # All checkout and confirmation paths serialize on the customer's row.
    lock_customer(db, account.id)
    today = local_today()
    selected = db.scalar(select(MealPlan).where(MealPlan.key == data.plan).with_for_update())
    if selected is None or not selected.active:
        raise HTTPException(409, "This meal plan is unavailable. Refresh your plans.")
    if data.expected_version is not None and selected.version != data.expected_version:
        raise HTTPException(409, "Plan terms changed. Return to meal plans and review the updated terms.")
    plan = plan_terms(selected)
    if not today <= data.starts_on <= date.max - timedelta(days=plan["days"]):
        raise HTTPException(422, "Choose a valid start date today or later.")
    end = data.starts_on + timedelta(days=plan["days"] - 1)
    conflict = purchase_conflict(db, account.id, data.starts_on, end, today)
    if conflict:
        raise HTTPException(409, conflict)
    db.refresh(account)
    address, pincode = select_delivery(db, account, data.service_mode)
    request = SubscriptionPaymentRequest
    row = db.scalar(select(request).where(
        request.customer_id == account.id, request.subscription_id.is_(None), request.paid_at.is_(None),
        request.plan_name == plan["name"], request.price_rupees == plan["price_rupees"], request.credits == plan["credits"],
        request.starts_on == data.starts_on, request.ends_on == end, request.payment_method == data.payment_method,
        request.default_service_mode == data.service_mode, request.default_delivery_address == address,
        request.default_delivery_pincode == pincode)
        .order_by(request.id.desc()).limit(1))
    existing = row is not None
    if not existing:
        row = request(customer_id=account.id, plan_name=plan["name"], price_rupees=plan["price_rupees"],
                      credits=plan["credits"], starts_on=data.starts_on, ends_on=end, payment_method=data.payment_method,
                      default_service_mode=data.service_mode, default_delivery_address=address, default_delivery_pincode=pincode)
        if data.payment_method == "razorpay":
            row.razorpay_order_id = gateway.create_order(row.price_rupees * 100)
        db.add(row)
        db.flush()
    result = describe_request(row, today, db)
    if row.razorpay_order_id:
        # Recover a previously captured payment before offering another payment dialog.
        if existing:
            payment_id = gateway.reconcile_order(row.razorpay_order_id, row.price_rupees * 100)
            if payment_id:
                record_payment(row, db, payment_id=payment_id)
                return describe_request(row, today, db)
        result["checkout"] = gateway.checkout_options(row.razorpay_order_id, row.price_rupees * 100)
    db.commit()
    return result


def owned_online_request(request_id, account, db):
    lock_customer(db, account.id)
    row = db.scalar(select(SubscriptionPaymentRequest).where(
        SubscriptionPaymentRequest.id == request_id, SubscriptionPaymentRequest.customer_id == account.id).with_for_update())
    if row is None:
        raise HTTPException(404, "Payment request not found.")
    if row.payment_method != "razorpay" or not row.razorpay_order_id:
        raise HTTPException(409, "This subscription uses counter payment.")
    return row


def record_payment(row, db, *, payment_id=None, confirmed_by=None, conflict=None):
    row.razorpay_payment_id = payment_id
    row.paid_at = datetime.now(timezone.utc)
    if not conflict:
        subscription = Subscription(customer_id=row.customer_id, plan_name=row.plan_name,
            price_rupees=row.price_rupees, credits=row.credits, starts_on=row.starts_on, ends_on=row.ends_on,
            payment_method=row.payment_method, razorpay_order_id=row.razorpay_order_id,
            razorpay_payment_id=payment_id, confirmed_at=row.paid_at, confirmed_by=confirmed_by,
            default_service_mode=row.default_service_mode, default_delivery_address=row.default_delivery_address,
            default_delivery_pincode=row.default_delivery_pincode)
        db.add(subscription)
        db.flush()
        row.subscription_id = subscription.id
        from .notifications import subscription_payment_notice
        subscription_payment_notice(db, subscription)
    db.commit()


@router.post("/customer/subscriptions/{subscription_id}/verify-payment", dependencies=[Depends(allow_write)])
def verify_payment(subscription_id: int, data: VerifyPayment,
                   account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    row = owned_online_request(subscription_id, account, db)
    if data.razorpay_order_id != row.razorpay_order_id:
        raise HTTPException(400, "Payment order does not match the subscription.")
    gateway.verify_signature(row.razorpay_order_id, data.razorpay_payment_id, data.razorpay_signature)
    if row.paid_at is not None:
        if row.razorpay_payment_id != data.razorpay_payment_id:
            raise HTTPException(409, "Subscription payment already confirmed.")
    else:
        conflict = payment_request_conflict(db, row, local_today(), lock=True)
        payment_id = gateway.captured_payment(row.razorpay_order_id, data.razorpay_payment_id,
                                              row.price_rupees * 100, allow_capture=not conflict)
        record_payment(row, db, payment_id=payment_id, conflict=conflict)
    return describe_request(row, local_today(), db)


@router.post("/customer/subscriptions/{subscription_id}/resume-payment", dependencies=[Depends(allow_write)])
def resume_payment(subscription_id: int, account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    row = owned_online_request(subscription_id, account, db)
    today = local_today()
    conflict = payment_request_conflict(db, row, today, lock=True) if row.paid_at is None else None
    if row.paid_at is None:
        payment_id = gateway.reconcile_order(row.razorpay_order_id, row.price_rupees * 100, allow_capture=not conflict)
        if payment_id:
            record_payment(row, db, payment_id=payment_id, conflict=conflict)
        elif conflict:
            raise HTTPException(409, conflict)
    result = describe_request(row, today, db)
    if row.paid_at is None and row.starts_on >= today:
        result["checkout"] = gateway.checkout_options(row.razorpay_order_id, row.price_rupees * 100)
    return result


@router.get("/admin/counter-payments")
def pending_payments(include_history: bool = False, account: Customer = Depends(admin_account),
                     db: Session = Depends(database_session)):
    today = local_today()
    request = SubscriptionPaymentRequest
    query = select(request, Customer.full_name).join(Customer, Customer.id == request.customer_id)
    if include_history:
        query = query.order_by(request.id.desc())
    else:
        query = query.where(request.payment_method == "counter", request.paid_at.is_(None), request.starts_on >= today)
        query = query.order_by(request.starts_on, request.id)
    rows = db.execute(query)
    result = []
    for row, name in rows:
        item = describe_request(row, today, db)
        status = item["status"]
        if status not in ("refunded", "refund_pending"):
            status = "paid" if row.subscription_id is not None else "review" if row.paid_at else (
                "pending" if row.starts_on >= today else "closed")
        result.append(dict(item, customer_name=name, payment_status=status))
    return result


@router.post("/admin/counter-payments/{subscription_id}/confirm", dependencies=[Depends(allow_write)])
def confirm(subscription_id: int, account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    request = SubscriptionPaymentRequest
    owner = db.scalar(select(request.customer_id).where(request.id == subscription_id))
    if owner is None:
        raise HTTPException(404, "Payment request not found.")
    lock_customer(db, owner)
    row = db.scalar(select(request).where(request.id == subscription_id).with_for_update())
    if row.payment_method != "counter":
        raise HTTPException(409, "Online payments must be verified by Razorpay.")
    today = local_today()
    if row.paid_at is None:
        if row.starts_on < today:
            raise HTTPException(409, "Start date has passed. A new checkout is required.")
        conflict = payment_request_conflict(db, row, today, lock=True)
        if conflict:
            raise HTTPException(409, conflict)
        record_payment(row, db, confirmed_by=account.id)
    return describe_request(row, today, db)
