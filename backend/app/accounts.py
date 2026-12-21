import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .config import CORS_ORIGINS
from .database import Base, engine


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (CheckConstraint("NOT (is_admin AND is_staff)", name="ck_account_single_privileged_role"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    mobile: Mapped[str | None] = mapped_column(String(13), unique=True)
    is_admin: Mapped[bool] = mapped_column(default=False, server_default="false")
    is_staff: Mapped[bool] = mapped_column(default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    delivery_address: Mapped[str | None] = mapped_column(String(350))
    delivery_locality: Mapped[str | None] = mapped_column(String(120))
    delivery_pincode: Mapped[str | None] = mapped_column(String(6))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_notifications_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_hash: Mapped[str] = mapped_column(String(192))

    @property
    def role(self):
        return "admin" if self.is_admin else "staff" if self.is_staff else "customer"


class CustomerSession(Base):
    __tablename__ = "customer_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


def database_session():
    with Session(engine) as db:
        yield db


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    mobile: str = Field(min_length=10, max_length=24)
    password: SecretStr = Field(min_length=8, max_length=128)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identifier: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)
    remember: bool = False


def normalize_mobile(value: str):
    match = re.fullmatch(r"(?:\+?91)?([6-9][0-9]{9})", re.sub(r"[ ()-]", "", value.strip()))
    return "+91" + match[1] if match else None


def hash_password(password: str, salt: bytes):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3,
                          maxmem=64 * 1024 * 1024, dklen=32).hex()


def token_digest(token: str):
    return hashlib.sha256(token.encode()).hexdigest()


COOKIE = "mealnexus_customer"
router = APIRouter(prefix="/api")


def allow_write(request: Request):
    origin = request.headers.get("origin")
    if request.headers.get("x-mealnexus-client") != "web" or (origin and origin not in CORS_ORIGINS):
        raise HTTPException(403, "Request origin is not allowed.")


# A bounded per-process limit for the local single-worker deployment.
_attempts = {}
_window_end = 0.0
_lock = Lock()


def limit_attempts(request: Request):
    global _window_end
    key = request.client.host if request.client else "local"
    with _lock:
        now = monotonic()
        if now >= _window_end:
            _attempts.clear()
            _window_end = now + 300
        if _attempts.get(key, 0) >= 30 or (key not in _attempts and len(_attempts) >= 4096):
            raise HTTPException(429, "Too many attempts. Try again later.")
        _attempts[key] = _attempts.get(key, 0) + 1


def create_account(data: Registration, db: Session, *, is_staff=False):
    name, email = data.full_name.strip(), data.email.strip().lower()
    mobile = normalize_mobile(data.mobile)
    if not name or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or not mobile:
        raise HTTPException(422, "Enter your full name, email address and a valid Indian mobile number.")
    salt = secrets.token_bytes(16)
    password_hash = salt.hex() + ":" + hash_password(data.password.get_secret_value(), salt)
    account = Customer(full_name=name, email=email, mobile=mobile, password_hash=password_hash,
                       is_staff=is_staff)
    db.add(account)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account already uses this email or mobile number.") from None
    return account


@router.post("/auth/register", status_code=201, dependencies=[Depends(allow_write), Depends(limit_attempts)])
def register(data: Registration, db: Session = Depends(database_session)):
    create_account(data, db)
    return {"created": True}


@router.post("/auth/signin", dependencies=[Depends(allow_write), Depends(limit_attempts)])
def signin(data: Login, request: Request, response: Response, db: Session = Depends(database_session)):
    identifier = data.identifier.strip().lower()
    mobile = normalize_mobile(identifier)
    lookup = Customer.email == identifier
    if mobile:
        lookup = or_(lookup, Customer.mobile == mobile)
    customer = db.scalar(select(Customer).where(lookup).with_for_update())
    salt, expected = customer.password_hash.split(":") if customer else ("00" * 16, "00" * 32)
    actual = hash_password(data.password.get_secret_value(), bytes.fromhex(salt))
    if not hmac.compare_digest(actual, expected) or customer is None or not customer.is_active:
        raise HTTPException(401, "Invalid email, mobile number, or password.")
    now = datetime.now(timezone.utc)
    lifetime = timedelta(days=30) if data.remember else timedelta(hours=12)
    token = secrets.token_urlsafe(32)
    previous = request.cookies.get(COOKIE, "")
    db.execute(delete(CustomerSession).where(or_(CustomerSession.expires_at <= now,
                                                CustomerSession.digest == token_digest(previous))))
    db.add(CustomerSession(digest=token_digest(token), customer_id=customer.id, expires_at=now + lifetime))
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/api",
                        secure=request.url.scheme == "https",
                        max_age=int(lifetime.total_seconds()) if data.remember else None)
    return {"authenticated": True, "role": customer.role}


def current_account(request: Request, response: Response, db: Session = Depends(database_session)):
    response.headers["Cache-Control"] = "no-store"
    digest = token_digest(request.cookies.get(COOKIE, ""))
    customer = db.scalar(select(Customer).join(CustomerSession).where(
        CustomerSession.digest == digest, CustomerSession.expires_at > datetime.now(timezone.utc),
        Customer.is_active.is_(True)))
    if not customer:
        raise HTTPException(401, "Please sign in.")
    return customer


@router.get("/auth/session")
def session_profile(account: Customer = Depends(current_account)):
    return {"role": account.role}


@router.get("/admin/dashboard")
def admin_dashboard(account: Customer = Depends(current_account)):
    if not account.is_admin:
        raise HTTPException(403, "Administrator access required.")
    return {"full_name": account.full_name}


@router.get("/customer/dashboard")
def dashboard(customer: Customer = Depends(current_account), db: Session = Depends(database_session)):
    if customer.role != "customer":
        raise HTTPException(403, "Customer access required.")
    from .subscriptions import Subscription, describe, local_today
    from .meals import dashboard_meals, now_ist
    today = local_today()
    rows = db.scalars(select(Subscription).where(
        Subscription.customer_id == customer.id, Subscription.confirmed_at.is_not(None), Subscription.ends_on >= today)
        .order_by(Subscription.starts_on, Subscription.id))
    subscriptions = []
    next_meal = None
    attendance_meal = None
    today_meal = None
    activity = []
    now = now_ist()
    for row in rows:
        item = describe(row, today)
        if item["status"] in ("active", "scheduled"):
            balance, upcoming_meal, recent, current_meal = dashboard_meals(db, row, now)
            item["remaining_credits"] = balance
            if next_meal is None and upcoming_meal:
                next_meal = upcoming_meal
            if item["status"] == "active":
                activity = recent
                today_meal = current_meal
                if current_meal and current_meal["status"] == "charged" and current_meal["service_mode"] == "dine_in":
                    attendance_meal = current_meal
        subscriptions.append(item)
    from .notifications import feed
    notices = feed(db, customer.id, limit=5)
    return {
        "customer": {"id": customer.id, "full_name": customer.full_name},
        "subscription": next((item for item in subscriptions if item["status"] == "active"), None),
        "upcoming_subscriptions": [item for item in subscriptions if item["status"] == "scheduled"],
        "pending_subscriptions": [],
        "today": today,
        "next_meal": next_meal,
        "attendance_meal": attendance_meal,
        "today_meal": today_meal,
        "meal_activity": activity,
        "notifications": notices["notifications"],
        "unread_notifications": notices["unread"],
    }


@router.post("/auth/signout", dependencies=[Depends(allow_write)])
def signout(request: Request, response: Response, db: Session = Depends(database_session)):
    digest = token_digest(request.cookies.get(COOKIE, ""))
    db.execute(delete(CustomerSession).where(CustomerSession.digest == digest))
    db.commit()
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict",
                           secure=request.url.scheme == "https")
    return {"signed_out": True}
