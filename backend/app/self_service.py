"""Self-service profile, password change and email recovery."""
import hmac
import logging
import re
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, model_validator
from sqlalchemy import DateTime, ForeignKey, String, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import config
from .accounts import (COOKIE, Customer, CustomerSession, allow_write, current_account,
                       database_session, hash_password, limit_attempts, normalize_mobile, token_digest)
from .database import Base
from .meals import aware
from .subscriptions import customer_account

router = APIRouter(prefix="/api")


class PasswordReset(Base):
    __tablename__ = "password_resets"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


Trimmed = Annotated[str, StringConstraints(strip_whitespace=True)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileInput(Input):
    full_name: Trimmed = Field(min_length=1, max_length=120)
    email: Trimmed = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    mobile: Trimmed = Field(min_length=10, max_length=24)
    delivery_address: Trimmed = Field(default="", max_length=350)
    delivery_locality: Trimmed = Field(default="", max_length=120)
    delivery_pincode: Trimmed = Field(default="", max_length=6)
    current_password: SecretStr = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def address_format(self):
        fields = (self.delivery_address, self.delivery_locality, self.delivery_pincode)
        if any(fields) and (not all(fields) or not re.fullmatch(r"[1-9][0-9]{5}", self.delivery_pincode)):
            raise ValueError("Enter address, locality and a valid six-digit PIN code.")
        return self


class PasswordChange(Input):
    current_password: SecretStr = Field(min_length=1, max_length=128)
    new_password: SecretStr = Field(min_length=8, max_length=128)


class ResetRequest(Input):
    identifier: Trimmed = Field(min_length=1, max_length=254)


class ResetComplete(Input):
    token: SecretStr = Field(min_length=40, max_length=64)
    new_password: SecretStr = Field(min_length=8, max_length=128)


def profile_dict(row):
    return {"id": row.id, "full_name": row.full_name, "email": row.email, "mobile": row.mobile,
            "delivery_address": row.delivery_address, "delivery_locality": row.delivery_locality,
            "delivery_pincode": row.delivery_pincode}


def locked_account(db, account_id):
    return db.scalar(select(Customer).where(Customer.id == account_id)
                     .with_for_update().execution_options(populate_existing=True))


def require_current_password(row, password):
    if not row or not row.is_active:
        raise HTTPException(401, "Please sign in.")
    salt, expected = row.password_hash.split(":")
    actual = hash_password(password.get_secret_value(), bytes.fromhex(salt))
    if not hmac.compare_digest(expected, actual):
        raise HTTPException(400, "Current password is incorrect.")


def invalidate_resets(db, customer_id):
    db.execute(delete(PasswordReset).where(PasswordReset.customer_id == customer_id))


def change_password(db, row, new_password):
    salt = secrets.token_bytes(16)
    row.password_hash = salt.hex() + ":" + hash_password(new_password.get_secret_value(), salt)
    invalidate_resets(db, row.id)
    db.execute(delete(CustomerSession).where(CustomerSession.customer_id == row.id))
    db.commit()


@router.get("/customer/profile")
def profile(account: Customer = Depends(customer_account)):
    return {"customer": profile_dict(account)}


@router.post("/customer/profile", dependencies=[Depends(allow_write), Depends(limit_attempts)])
def save_profile(data: ProfileInput, account: Customer = Depends(customer_account),
                 db: Session = Depends(database_session)):
    row = locked_account(db, account.id)
    require_current_password(row, data.current_password)
    mobile = normalize_mobile(data.mobile)
    if mobile is None:
        raise HTTPException(422, "Enter a valid Indian mobile number.")
    email = data.email.lower()
    if row.email != email:
        invalidate_resets(db, row.id)
    row.full_name, row.email, row.mobile = data.full_name, email, mobile
    row.delivery_address = data.delivery_address or None
    row.delivery_locality = data.delivery_locality or None
    row.delivery_pincode = data.delivery_pincode or None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account already uses this email or mobile number.") from None
    return {"customer": profile_dict(row)}


@router.post("/auth/password", dependencies=[Depends(allow_write), Depends(limit_attempts)])
def update_password(data: PasswordChange, request: Request, response: Response,
                    account: Customer = Depends(current_account), db: Session = Depends(database_session)):
    row = locked_account(db, account.id)
    require_current_password(row, data.current_password)
    if data.current_password.get_secret_value() == data.new_password.get_secret_value():
        raise HTTPException(422, "Choose a different new password.")
    change_password(db, row, data.new_password)
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict",
                           secure=request.url.scheme == "https")
    return {"changed": True}


def recovery_available():
    origin = urlsplit(config.PASSWORD_RESET_ORIGIN)
    safe_origin = origin.scheme == "https" or (origin.scheme == "http" and origin.hostname in ("localhost", "127.0.0.1"))
    return bool(config.SMTP_HOST and config.SMTP_FROM and safe_origin and origin.hostname and
                not origin.username and not origin.password and origin.path in ("", "/") and
                not origin.query and not origin.fragment and config.SMTP_SECURITY in ("ssl", "starttls"))


def deliver_reset(email, token):
    message = EmailMessage()
    message["From"] = config.SMTP_FROM
    message["To"] = email
    message["Subject"] = "MealNexus password recovery"
    url = config.PASSWORD_RESET_ORIGIN.rstrip("/") + "/reset-password#token=" + token
    message.set_content("Reset your MealNexus password within 20 minutes.\n" + url +
                        "\nIf you did not request this, you can ignore this message.")
    context = ssl.create_default_context()
    if config.SMTP_SECURITY == "ssl":
        connection = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=8, context=context)
    else:
        connection = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=8)
    with connection as smtp:
        if config.SMTP_SECURITY == "starttls":
            smtp.starttls(context=context)
        if config.SMTP_USERNAME:
            smtp.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
        smtp.send_message(message, to_addrs=[email])


def deliver_safely(email, token):
    try:
        deliver_reset(email, token)
    except (OSError, smtplib.SMTPException, ValueError):
        logging.getLogger(__name__).warning("Password recovery delivery failed.")


@router.post("/auth/forgot-password", dependencies=[Depends(allow_write), Depends(limit_attempts)])
def forgot_password(data: ResetRequest, background_tasks: BackgroundTasks, db: Session = Depends(database_session)):
    if not recovery_available():
        raise HTTPException(503, "Email recovery is unavailable. Contact the mess administrator.")
    # A uniform response avoids disclosing which customer accounts exist.
    result = {"accepted": True}
    identifier = data.identifier.lower()
    phone = normalize_mobile(identifier)
    lookup = or_(Customer.email == identifier, Customer.mobile == phone) if phone else Customer.email == identifier
    row = db.scalar(select(Customer).where(lookup, Customer.is_active.is_(True),
                                         Customer.is_staff.is_(False), Customer.is_admin.is_(False)).with_for_update())
    if row is None:
        return result
    now = datetime.now(timezone.utc)
    db.execute(delete(PasswordReset).where(PasswordReset.expires_at <= now))
    recent = db.scalar(select(PasswordReset.digest).where(PasswordReset.customer_id == row.id,
                                                         PasswordReset.created_at > now - timedelta(minutes=2)))
    if recent:
        return result
    token = secrets.token_urlsafe(32)
    digest = token_digest(token)
    email = row.email
    db.add(PasswordReset(digest=digest, customer_id=row.id, email=email, created_at=now,
                         expires_at=now + timedelta(minutes=20)))
    db.commit()
    background_tasks.add_task(deliver_safely, email, token)
    return result


@router.post("/auth/reset-password", dependencies=[Depends(allow_write), Depends(limit_attempts)])
def reset_password(data: ResetComplete, db: Session = Depends(database_session)):
    digest = token_digest(data.token.get_secret_value())
    request = db.get(PasswordReset, digest)
    row = locked_account(db, request.customer_id) if request else None
    # Re-read the token after obtaining the account lock, serializing competing resets and password changes.
    request = db.scalar(select(PasswordReset).where(PasswordReset.digest == digest)
                        .execution_options(populate_existing=True)) if row else None
    if (not request or not row.is_active or row.role != "customer" or row.email != request.email or
            aware(request.expires_at) <= datetime.now(timezone.utc)):
        raise HTTPException(400, "This reset link is invalid or expired.")
    change_password(db, row, data.new_password)
    return {"changed": True}
