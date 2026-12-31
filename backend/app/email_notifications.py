"""Verified email preferences and a durable transactional notification outbox."""
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, delete, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import config, mail_transport
from .accounts import Customer, allow_write, database_session, limit_attempts, token_digest
from .database import Base, engine
from .meals import MealBooking, aware
from .notifications import Notification
from .self_service import locked_account
from .subscriptions import customer_account

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)
RETRY_DELAYS = (60, 300, 900, 3600)
BATCH_SIZE = 10


class EmailVerification(Base):
    __tablename__ = "email_verifications"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class NotificationEmail(Base):
    __tablename__ = "notification_emails"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'sent', 'failed', 'cancelled')", name="ck_notification_email_status"),
        CheckConstraint("attempts >= 0", name="ck_notification_email_attempts"),
    )
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True)
    recipient: Mapped[str] = mapped_column(String(254))
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VerificationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr = Field(min_length=40, max_length=64)


class PreferenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


def delivery_available():
    return config.EMAIL_NOTIFICATIONS_ENABLED and mail_transport.available()


def preferences(account):
    return {"email_verified": account.email_verified_at is not None,
            "email_notifications_enabled": account.email_notifications_since is not None,
            "smtp_available": mail_transport.available(),
            "email_notifications_available": delivery_available()}


def invalidate_verification_tokens(db, customer_id):
    db.execute(delete(EmailVerification).where(EmailVerification.customer_id == customer_id))


def revoke_email_preferences(db, account, *, reset_verification=False):
    account.email_notifications_since = None
    if reset_verification:
        account.email_verified_at = None
    invalidate_verification_tokens(db, account.id)
    db.execute(update(NotificationEmail).where(
        NotificationEmail.notification_id.in_(select(Notification.id).where(Notification.customer_id == account.id)),
        NotificationEmail.status == "pending").values(status="cancelled"))


def deliver_verification(email, token):
    try:
        url = mail_transport.link("/verify-email#token=" + token)
        mail_transport.send(email, "Verify your MealNexus email",
                            "Confirm your email address within 30 minutes.\n" + url +
                            "\nIf you did not request this, you can ignore this message.")
    except (OSError, smtplib.SMTPException, ValueError):
        logger.warning("Email verification delivery failed.")


@router.post("/customer/email/verify-request", dependencies=[Depends(allow_write), Depends(limit_attempts)])
def request_verification(background_tasks: BackgroundTasks, account: Customer = Depends(customer_account),
                         db: Session = Depends(database_session)):
    if not mail_transport.available():
        raise HTTPException(503, "Email verification is unavailable. Contact the mess administrator.")
    row = locked_account(db, account.id)
    if not row.is_active or row.role != "customer":
        raise HTTPException(401, "Please sign in.")
    if row.email_verified_at is not None:
        return {"accepted": True}
    now = datetime.now(timezone.utc)
    recent = db.scalar(select(EmailVerification.digest).where(
        EmailVerification.customer_id == row.id, EmailVerification.created_at > now - timedelta(minutes=2)))
    if recent:
        return {"accepted": True}
    invalidate_verification_tokens(db, row.id)
    db.execute(delete(EmailVerification).where(EmailVerification.expires_at <= now))
    token = secrets.token_urlsafe(32)
    email = row.email
    db.add(EmailVerification(digest=token_digest(token), customer_id=row.id, email=email,
                             created_at=now, expires_at=now + timedelta(minutes=30)))
    db.commit()
    background_tasks.add_task(deliver_verification, email, token)
    return {"accepted": True}


@router.post("/auth/verify-email", dependencies=[Depends(allow_write), Depends(limit_attempts)])
def confirm_verification(data: VerificationInput, db: Session = Depends(database_session)):
    digest = token_digest(data.token.get_secret_value())
    token = db.get(EmailVerification, digest)
    row = locked_account(db, token.customer_id) if token else None
    token = db.scalar(select(EmailVerification).where(EmailVerification.digest == digest)
                      .execution_options(populate_existing=True)) if row else None
    now = datetime.now(timezone.utc)
    if (not row or not token or not row.is_active or row.role != "customer" or
            row.email != token.email or aware(token.expires_at) <= now):
        raise HTTPException(400, "This verification link is invalid or expired.")
    row.email_verified_at = now
    invalidate_verification_tokens(db, row.id)
    db.commit()
    return {"verified": True}


@router.post("/customer/email/preferences", dependencies=[Depends(allow_write)])
def set_preferences(data: PreferenceInput, account: Customer = Depends(customer_account),
                    db: Session = Depends(database_session)):
    row = locked_account(db, account.id)
    if not row.is_active or row.role != "customer":
        raise HTTPException(401, "Please sign in.")
    if data.enabled:
        if not delivery_available():
            raise HTTPException(503, "Email alerts are currently unavailable.")
        if row.email_verified_at is None:
            raise HTTPException(409, "Verify your email address first.")
        if row.email_notifications_since is None:
            row.email_notifications_since = datetime.now(timezone.utc)
    elif row.email_notifications_since is not None:
        revoke_email_preferences(db, row)
    db.commit()
    return preferences(row)


def eligible(account, occurred_at):
    return bool(account and account.is_active and account.role == "customer" and
                account.email_verified_at and account.email_notifications_since and
                aware(occurred_at) >= aware(account.email_notifications_since))


def enqueue_notification(db, notification_id, customer_id, occurred_at):
    account = db.get(Customer, customer_id)
    if eligible(account, occurred_at):
        db.add(NotificationEmail(notification_id=notification_id, recipient=account.email,
                                 next_attempt_at=datetime.now(timezone.utc)))


def reminder_current(db, notice, now):
    if notice.kind != "reminder":
        return True
    parts = notice.event_key.split(":")
    if len(parts) != 3 or parts[0] != "booking" or not parts[1].isdigit():
        return False
    booking = db.get(MealBooking, int(parts[1]))
    return bool(booking and booking.skip_requested_at is None and booking.closed_at is None
                and aware(booking.cutoff_at) >= now)


def staff_event_allows_email(event_key):
    """Suppress obsolete kitchen and attendance emails already in the outbox."""
    parts = event_key.split(":")
    if parts[0] in ("booking", "order"):
        if len(parts) == 4 and parts[2] == "kitchen":
            return parts[3] == "ready"
        if len(parts) == 3 and parts[2] == "attendance":
            return False
    return True


def deliver_notification(db, notification_id, now):
    row = db.scalar(select(NotificationEmail).where(
        NotificationEmail.notification_id == notification_id, NotificationEmail.status == "pending",
        NotificationEmail.next_attempt_at <= now).with_for_update(skip_locked=True))
    if not row:
        return
    notice = db.get(Notification, row.notification_id)
    account = db.get(Customer, notice.customer_id)
    if (not eligible(account, notice.created_at) or account.email != row.recipient
            or not staff_event_allows_email(notice.event_key) or not reminder_current(db, notice, now)):
        row.status = "cancelled"
        db.commit()
        return
    row.attempts += 1
    row.last_attempt_at = now
    try:
        message_id = f"<mealnexus-notification-{notice.id}@{mail_transport.sender_domain()}>"
        subject = "Your MealNexus meal is ready" if notice.event_key.endswith(":kitchen:ready") else "MealNexus notification"
        mail_transport.send(row.recipient, subject,
                            notice.title + "\n" + notice.message + "\n\nView notifications: " +
                            mail_transport.link("/customer/notifications"), message_id=message_id)
    except (OSError, smtplib.SMTPException, ValueError):
        logger.warning("Notification email delivery failed.")
        if row.attempts > len(RETRY_DELAYS):
            row.status = "failed"
        else:
            row.next_attempt_at = now + timedelta(seconds=RETRY_DELAYS[row.attempts - 1])
    else:
        row.status = "sent"
        row.sent_at = datetime.now(timezone.utc)
    db.commit()


def email_tick():
    if not delivery_available():
        return
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        ids = list(db.scalars(select(NotificationEmail.notification_id).where(
            NotificationEmail.status == "pending", NotificationEmail.next_attempt_at <= now)
            .order_by(NotificationEmail.next_attempt_at, NotificationEmail.notification_id).limit(BATCH_SIZE)))
    for notification_id in ids:
        with Session(engine) as db:
            deliver_notification(db, notification_id, datetime.now(timezone.utc))
