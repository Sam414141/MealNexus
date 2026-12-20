"""Prepaid lunch subscriptions with counter or Razorpay test payments."""
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .accounts import Customer, allow_write, current_account, database_session
from .database import Base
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
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    plan_name: Mapped[str] = mapped_column(String(64))
    price_rupees: Mapped[int]
    credits: Mapped[int]
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    payment_method: Mapped[str] = mapped_column(String(16), default="counter", server_default="counter")
    razorpay_order_id: Mapped[str | None] = mapped_column(String(96))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(96))


class Checkout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    expected_version: int | None = Field(default=None, ge=1)
    starts_on: date
    payment_method: Literal["counter", "razorpay"] = "counter"


class VerifyPayment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    razorpay_order_id: str = Field(pattern=r"^order_[A-Za-z0-9]{1,80}$")
    razorpay_payment_id: str = Field(pattern=r"^pay_[A-Za-z0-9]{1,80}$")
    razorpay_signature: str = Field(pattern=r"^[0-9a-f]{64}$")


def local_today():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def describe(row, today):
    if row.confirmed_at is None:
        status = "pending_payment" if row.starts_on >= today else "payment_window_closed"
    elif row.ends_on < today:
        status = "expired"
    elif row.starts_on > today:
        status = "scheduled"
    else:
        status = "active"
    return {"id": row.id, "plan_name": row.plan_name, "price_rupees": row.price_rupees,
            "credits": row.credits, "starts_on": row.starts_on, "ends_on": row.ends_on,
            "status": status, "confirmed_at": row.confirmed_at, "payment_method": row.payment_method}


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
    rows = db.scalars(select(Subscription).where(Subscription.customer_id == account.id)
                      .order_by(Subscription.starts_on.desc(), Subscription.id.desc()))
    return {
        "customer": {"id": account.id, "full_name": account.full_name},
        "today": today,
        "plans": {row.key: dict(plan_terms(row), version=row.version) for row in db.scalars(
            select(MealPlan).where(MealPlan.active.is_(True)).order_by(MealPlan.credits, MealPlan.key))},
        "razorpay_available": gateway.available(),
        "subscriptions": [describe(row, today) for row in rows],
    }


@router.post("/customer/subscriptions", status_code=201, dependencies=[Depends(allow_write)])
def checkout(data: Checkout, account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    # Serialize date-range reservations even when the customer's first two requests arrive together.
    db.execute(select(Customer.id).where(Customer.id == account.id).with_for_update())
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
    overlaps = select(Subscription.id).where(
        Subscription.customer_id == account.id, Subscription.starts_on <= end,
        Subscription.ends_on >= data.starts_on,
        (Subscription.confirmed_at.is_not(None)) | (Subscription.starts_on >= today) |
        (Subscription.payment_method == "razorpay"))
    if db.scalar(overlaps):
        raise HTTPException(409, "Those dates overlap an existing subscription or pending payment.")
    row = Subscription(customer_id=account.id, plan_name=plan["name"], price_rupees=plan["price_rupees"],
                       credits=plan["credits"], starts_on=data.starts_on, ends_on=end,
                       payment_method=data.payment_method)
    if data.payment_method == "razorpay":
        row.razorpay_order_id = gateway.create_order(row.price_rupees * 100)
    db.add(row)
    db.commit()
    result = describe(row, today)
    if row.razorpay_order_id:
        result["checkout"] = gateway.checkout_options(row.razorpay_order_id, row.price_rupees * 100)
    return result


def owned_online_subscription(subscription_id, account, db):
    row = db.scalar(select(Subscription).where(
        Subscription.id == subscription_id, Subscription.customer_id == account.id).with_for_update())
    if row is None:
        raise HTTPException(404, "Subscription not found.")
    if row.payment_method != "razorpay" or not row.razorpay_order_id:
        raise HTTPException(409, "This subscription uses counter payment.")
    return row


def record_online_payment(row, payment_id, db):
    row.razorpay_payment_id = payment_id
    row.confirmed_at = datetime.now(timezone.utc)
    from .notifications import subscription_payment_notice
    subscription_payment_notice(db, row)
    db.commit()


@router.post("/customer/subscriptions/{subscription_id}/verify-payment", dependencies=[Depends(allow_write)])
def verify_payment(subscription_id: int, data: VerifyPayment,
                   account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    row = owned_online_subscription(subscription_id, account, db)
    if data.razorpay_order_id != row.razorpay_order_id:
        raise HTTPException(400, "Payment order does not match the subscription.")
    gateway.verify_signature(row.razorpay_order_id, data.razorpay_payment_id, data.razorpay_signature)
    if row.confirmed_at is not None:
        if row.razorpay_payment_id != data.razorpay_payment_id:
            raise HTTPException(409, "Subscription payment already confirmed.")
    else:
        payment_id = gateway.captured_payment(row.razorpay_order_id, data.razorpay_payment_id, row.price_rupees * 100)
        record_online_payment(row, payment_id, db)
    return describe(row, local_today())


@router.post("/customer/subscriptions/{subscription_id}/resume-payment", dependencies=[Depends(allow_write)])
def resume_payment(subscription_id: int, account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    row = owned_online_subscription(subscription_id, account, db)
    if row.confirmed_at is None:
        payment_id = gateway.reconcile_order(row.razorpay_order_id, row.price_rupees * 100)
        if payment_id:
            record_online_payment(row, payment_id, db)
    today = local_today()
    result = describe(row, today)
    if row.confirmed_at is None and row.starts_on >= today:
        result["checkout"] = gateway.checkout_options(row.razorpay_order_id, row.price_rupees * 100)
    return result


@router.get("/admin/counter-payments")
def pending_payments(include_history: bool = False, account: Customer = Depends(admin_account),
                     db: Session = Depends(database_session)):
    today = local_today()
    query = select(Subscription, Customer.full_name).join(Customer, Customer.id == Subscription.customer_id)
    if include_history:
        query = query.order_by(Subscription.id.desc())
    else:
        query = query.where(Subscription.payment_method == "counter", Subscription.confirmed_at.is_(None), Subscription.starts_on >= today)
        query = query.order_by(Subscription.starts_on, Subscription.id)
    rows = db.execute(query)
    return [
        dict(describe(row, today), customer_name=name,
             payment_status="paid" if row.confirmed_at is not None else
             ("pending" if row.starts_on >= today else "closed"))
        for row, name in rows
    ]


@router.post("/admin/counter-payments/{subscription_id}/confirm", dependencies=[Depends(allow_write)])
def confirm(subscription_id: int, account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    row = db.scalar(select(Subscription).where(Subscription.id == subscription_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Subscription not found.")
    if row.payment_method != "counter":
        raise HTTPException(409, "Online payments must be verified by Razorpay.")
    today = local_today()
    if row.confirmed_at is None:
        if row.starts_on < today:
            raise HTTPException(409, "Start date has passed. A new checkout is required.")
        row.confirmed_at = datetime.now(timezone.utc)
        row.confirmed_by = account.id
        from .notifications import subscription_payment_notice
        subscription_payment_notice(db, row)
        db.commit()
    return describe(row, today)
