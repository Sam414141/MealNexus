"""Exceptional refund requests owned by customers and reviewed by administrators."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .accounts import Customer, allow_write, database_session
from .database import Base
from .food import RegularOrder, order_payment_status
from .meals import CreditEntry, MealBooking, aware
from .notifications import emit
from .staff import KitchenTask, MealAttendance
from .subscriptions import (Subscription, SubscriptionPaymentRequest, admin_account, customer_account,
                            describe, describe_request, local_today, lock_customer)
from .timings import IST
from . import razorpay_gateway as gateway

router = APIRouter(prefix="/api")
Source = Literal["order", "subscription", "payment_request"]
SOURCES = {"order": (RegularOrder, "order_id", "ORD"),
           "subscription": (Subscription, "subscription_id", "SUB"),
           "payment_request": (SubscriptionPaymentRequest, "payment_request_id", "REQ")}


class RefundRequest(Base):
    __tablename__ = "refund_requests"
    __table_args__ = (
        UniqueConstraint("order_id", name="uq_refund_order"),
        UniqueConstraint("subscription_id", name="uq_refund_subscription"),
        UniqueConstraint("payment_request_id", name="uq_refund_payment_request"),
        UniqueConstraint("refund_reference", name="uq_refund_reference"),
        CheckConstraint("(CASE WHEN order_id IS NULL THEN 0 ELSE 1 END + "
                        "CASE WHEN subscription_id IS NULL THEN 0 ELSE 1 END + "
                        "CASE WHEN payment_request_id IS NULL THEN 0 ELSE 1 END) = 1", name="ck_refund_source"),
        CheckConstraint("amount_rupees > 0", name="ck_refund_amount"),
        CheckConstraint("status IN ('pending','rejected','approved','refunded')", name="ck_refund_status"),
        CheckConstraint("(status = 'pending' AND reviewed_at IS NULL AND reviewed_by IS NULL AND decision_reason IS NULL) OR "
                        "(status <> 'pending' AND reviewed_at IS NOT NULL AND reviewed_by IS NOT NULL AND decision_reason IS NOT NULL)",
                        name="ck_refund_review_fields"),
        CheckConstraint("(status = 'refunded' AND settled_at IS NOT NULL AND settled_by IS NOT NULL AND refund_reference IS NOT NULL) OR "
                        "(status <> 'refunded' AND settled_at IS NULL AND settled_by IS NULL AND refund_reference IS NULL)",
                        name="ck_refund_settlement_fields"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("regular_orders.id"))
    subscription_id: Mapped[int | None] = mapped_column(ForeignKey("subscriptions.id"))
    payment_request_id: Mapped[int | None] = mapped_column(ForeignKey("subscription_payment_requests.id"))
    amount_rupees: Mapped[int]
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    decision_reason: Mapped[str | None] = mapped_column(String(500))
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settled_by: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    refund_reference: Mapped[str | None] = mapped_column(String(96))


class RefundInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: Source
    reference_id: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=500)


class RefundDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=1, max_length=500)


class RefundSettlement(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reference: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,95}$")


def payment_info(source, record):
    _, _, prefix = SOURCES[source]
    return {"source": source, "reference_id": record.id, "reference": f"{prefix}-{record.id}",
            "amount_rupees": record.total_rupees if source == "order" else record.price_rupees,
            "description": "Regular food order" if source == "order" else record.plan_name,
            "payment_method": record.payment_method}


def request_source(review):
    for source, (model, field, _) in SOURCES.items():
        reference_id = getattr(review, field)
        if reference_id is not None:
            return source, model, reference_id
    raise ValueError("Refund record has no payment source.")


def paid_record(source, record):
    if source == "payment_request":
        return record.paid_at is not None and record.subscription_id is None
    return record.confirmed_at is not None


def unused_subscription(db, subscription_id):
    bookings = select(MealBooking.id).where(MealBooking.subscription_id == subscription_id)
    charged = db.scalar(select(CreditEntry.id).where(CreditEntry.booking_id.in_(bookings), CreditEntry.delta == -1,
        ~CreditEntry.booking_id.in_(select(CreditEntry.booking_id).where(CreditEntry.delta == 1))).limit(1))
    attended = db.scalar(select(MealAttendance.id).where(MealAttendance.booking_id.in_(bookings)).limit(1))
    prepared = db.scalar(select(KitchenTask.id).where(KitchenTask.booking_id.in_(bookings),
                                                     KitchenTask.status != "pending").limit(1))
    return charged is None and attended is None and prepared is None


def eligible_refund(db, source, record):
    return (paid_record(source, record) and record.refunded_at is None and
            (source != "subscription" or unused_subscription(db, record.id)))


def review_details(review):
    return {"id": review.id, "status": review.status, "reason": review.reason,
            "requested_at": review.requested_at, "reviewed_at": review.reviewed_at,
            "decision_reason": review.decision_reason, "amount_rupees": review.amount_rupees,
            "settled_at": review.settled_at, "refund_reference": review.refund_reference}


def describe_review(db, review):
    source, model, reference_id = request_source(review)
    record = db.get(model, reference_id)
    return dict(payment_info(source, record), **review_details(review),
                can_approve=review.status == "pending" and eligible_refund(db, source, record))


@router.get("/customer/purchase-history")
def customer_purchase_history(account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    today = local_today()
    reviews = {}
    for review in db.scalars(select(RefundRequest).where(RefundRequest.customer_id == account.id)):
        source, _, reference_id = request_source(review)
        reviews[source, reference_id] = review

    purchases = []
    for source, (model, _, _) in SOURCES.items():
        rows = select(model).where(model.customer_id == account.id)
        if source == "payment_request":
            rows = rows.where(model.subscription_id.is_(None))
        for record in db.scalars(rows):
            plan_status = None
            if source == "order":
                status = order_payment_status(record)
                recorded_at = record.created_at
            elif source == "subscription":
                plan_status = describe(record, today)["status"]
                status = "refunded" if plan_status == "refunded" else "paid"
                recorded_at = record.confirmed_at
            else:
                status = describe_request(record, today, db)["status"]
                recorded_at = record.paid_at

            review = reviews.get((source, record.id))
            purchases.append(dict(payment_info(source, record),
                date=aware(recorded_at).astimezone(IST).date() if recorded_at else record.starts_on,
                payment_status="paid" if status == "refund_pending" else status,
                plan_status=plan_status if plan_status in {"active", "scheduled", "expired"} else None,
                refund=review_details(review) if review else None,
                can_request_refund=review is None and eligible_refund(db, source, record)))

    purchases.sort(key=lambda item: (item["date"], item["reference_id"]), reverse=True)
    return {"customer": {"id": account.id, "full_name": account.full_name}, "purchases": purchases}


@router.get("/customer/refunds")
def customer_refunds(account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    reviews = list(db.scalars(select(RefundRequest).where(RefundRequest.customer_id == account.id)
                              .order_by(RefundRequest.id.desc())))
    reviewed = {(source, reference_id) for source, _, reference_id in map(request_source, reviews)}
    payments = []
    for source, (model, _, _) in SOURCES.items():
        for record in db.scalars(select(model).where(model.customer_id == account.id).order_by(model.id.desc())):
            if (source, record.id) not in reviewed and eligible_refund(db, source, record):
                payments.append(payment_info(source, record))
    return {"customer": {"id": account.id, "full_name": account.full_name}, "payments": payments,
            "requests": [describe_review(db, row) for row in reviews]}


@router.post("/customer/refunds", status_code=201, dependencies=[Depends(allow_write)])
def request_refund(data: RefundInput, account: Customer = Depends(customer_account),
                   db: Session = Depends(database_session)):
    model, field, _ = SOURCES[data.source]
    lock_customer(db, account.id)
    record = db.scalar(select(model).where(model.id == data.reference_id, model.customer_id == account.id).with_for_update())
    if record is None:
        raise HTTPException(404, "Payment not found.")
    review = db.scalar(select(RefundRequest).where(getattr(RefundRequest, field) == record.id))
    if review is None:
        if not eligible_refund(db, data.source, record):
            raise HTTPException(409, "Refunds require a confirmed payment, and subscriptions must have no credits used.")
        review = RefundRequest(customer_id=account.id, **{field: record.id},
            amount_rupees=payment_info(data.source, record)["amount_rupees"], reason=data.reason,
            status="pending", requested_at=datetime.now(timezone.utc))
        db.add(review)
        db.flush()
        emit(db, account.id, f"refund:{review.id}:requested", "order", "Refund review requested",
             "The mess administrator will review your exceptional refund request.", review.requested_at)
        db.commit()
    return describe_review(db, review)


@router.get("/admin/refunds")
def admin_refunds(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    rows = db.execute(select(RefundRequest, Customer.full_name).join(Customer, Customer.id == RefundRequest.customer_id)
                      .order_by(RefundRequest.id.desc()))
    return {"admin": {"full_name": account.full_name},
            "requests": [dict(describe_review(db, row), customer_name=name) for row, name in rows]}


def locked_review(db, review_id):
    review = db.get(RefundRequest, review_id)
    if review is None:
        raise HTTPException(404, "Refund request not found.")
    lock_customer(db, review.customer_id)
    source, model, reference_id = request_source(review)
    record = db.scalar(select(model).where(model.id == reference_id).with_for_update())
    review = db.scalar(select(RefundRequest).where(RefundRequest.id == review_id).with_for_update()
                       .execution_options(populate_existing=True))
    return review, source, record


@router.post("/admin/refunds/{review_id}/review", dependencies=[Depends(allow_write)])
def review_refund(review_id: int, data: RefundDecision, account: Customer = Depends(admin_account),
                  db: Session = Depends(database_session)):
    review, source, record = locked_review(db, review_id)
    if review.status != "pending":
        if review.decision_reason == data.reason and (review.status == data.decision or
                (review.status == "refunded" and data.decision == "approved")):
            return describe_review(db, review)
        raise HTTPException(409, "This refund request has already been reviewed.")
    now = datetime.now(timezone.utc)
    if data.decision == "approved":
        if not eligible_refund(db, source, record):
            raise HTTPException(409, "Refund is ineligible. Subscriptions must have no credits used.")
        if source in ("order", "subscription"):
            record.refund_approved_at = now
        if source == "subscription":
            db.execute(update(MealBooking).where(MealBooking.subscription_id == record.id,
                       MealBooking.closed_at.is_(None), MealBooking.skip_requested_at.is_(None)).values(closed_at=now))
    review.status = data.decision
    review.reviewed_at, review.reviewed_by, review.decision_reason = now, account.id, data.reason
    title = "Refund approved · awaiting manual settlement" if data.decision == "approved" else "Refund request rejected"
    emit(db, review.customer_id, f"refund:{review.id}:{data.decision}", "order", title,
         "View the decision in Purchase History.", now)
    db.commit()
    return describe_review(db, review)


@router.post("/admin/refunds/{review_id}/settle", dependencies=[Depends(allow_write)])
def settle_refund(review_id: int, data: RefundSettlement, account: Customer = Depends(admin_account),
                  db: Session = Depends(database_session)):
    review, source, record = locked_review(db, review_id)
    if review.status == "refunded" and review.refund_reference == data.reference:
        return describe_review(db, review)
    if review.status != "approved":
        raise HTTPException(409, "Approve the refund before recording manual settlement.")
    if not eligible_refund(db, source, record):
        raise HTTPException(409, "This payment is no longer eligible for a refund.")
    if db.scalar(select(RefundRequest.id).where(RefundRequest.refund_reference == data.reference)) is not None:
        raise HTTPException(409, "This refund reference is already recorded.")
    if record.payment_method == "razorpay":
        gateway.verify_processed_refund(record.razorpay_payment_id, data.reference, review.amount_rupees * 100)
    now = datetime.now(timezone.utc)
    record.refunded_at = now
    review.status = "refunded"
    review.settled_at, review.settled_by, review.refund_reference = now, account.id, data.reference
    try:
        emit(db, review.customer_id, f"refund:{review.id}:settled", "order", "Refund recorded",
             f"The mess recorded your approved refund of ₹{review.amount_rupees}.", now)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This refund reference has already been recorded.") from None
    return describe_review(db, review)
