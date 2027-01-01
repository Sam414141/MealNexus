"""Published daily menus and regular paid food orders."""
import base64
import binascii
from datetime import date, datetime, timezone
from io import BytesIO
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, LargeBinary, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .accounts import Customer, allow_write, current_account, database_session
from .database import Base
from .meals import MealBooking, CreditEntry, aware, day_status, now_ist
from .subscriptions import Subscription, VerifyPayment, admin_account, customer_account, local_today
from . import razorpay_gateway as gateway
from .timings import service_window, timing_for, timing_versions

router = APIRouter(prefix="/api")
Category = Literal["Thali", "Curry", "Dal & Rice", "Breads & Sides", "Beverage"]
MenuType = Literal["regular", "subscription"]
MAX_PHOTO_BYTES = 2 * 1024 * 1024
MAX_PHOTO_PIXELS = 16_000_000


class FoodPhoto(Base):
    __tablename__ = "food_photos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)


class FoodItem(Base):
    __tablename__ = "food_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(32))
    price_rupees: Mapped[int]
    subscription_lunch: Mapped[bool]
    photo_id: Mapped[str | None] = mapped_column(ForeignKey("food_photos.id"))


class DailyMenu(Base):
    __tablename__ = "daily_menus"
    __table_args__ = (
        UniqueConstraint("service_date", "menu_type", name="uq_daily_menu_date_type"),
        CheckConstraint("menu_type IN ('regular', 'subscription')", name="ck_daily_menu_type"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    service_date: Mapped[date]
    menu_type: Mapped[str] = mapped_column(String(16), server_default="regular")
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[int] = mapped_column(ForeignKey("customers.id"))


class DailyMenuItem(Base):
    __tablename__ = "daily_menu_items"
    __table_args__ = (
        UniqueConstraint("menu_id", "food_item_id", name="uq_daily_menu_food"),
        CheckConstraint("price_rupees > 0", name="ck_daily_menu_price"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    menu_id: Mapped[int] = mapped_column(ForeignKey("daily_menus.id"), index=True)
    food_item_id: Mapped[int] = mapped_column(ForeignKey("food_items.id"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(32))
    price_rupees: Mapped[int]
    subscription_lunch: Mapped[bool]
    available: Mapped[bool]
    photo_id: Mapped[str | None] = mapped_column(ForeignKey("food_photos.id"))


class RegularOrder(Base):
    __tablename__ = "regular_orders"
    __table_args__ = (
        UniqueConstraint("customer_id", "request_id", name="uq_regular_order_request"),
        UniqueConstraint("razorpay_order_id", name="uq_regular_razorpay_order"),
        UniqueConstraint("razorpay_payment_id", name="uq_regular_razorpay_payment"),
        CheckConstraint("total_rupees > 0", name="ck_regular_order_total"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(36))
    service_date: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fulfillment: Mapped[str] = mapped_column(String(16))
    instructions: Mapped[str] = mapped_column(String(300))
    total_rupees: Mapped[int]
    payment_method: Mapped[str] = mapped_column(String(16))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refund_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    razorpay_order_id: Mapped[str | None] = mapped_column(String(96))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(96))


class RegularOrderLine(Base):
    __tablename__ = "regular_order_lines"
    __table_args__ = (
        UniqueConstraint("order_id", "food_item_id", name="uq_regular_order_food"),
        CheckConstraint("quantity > 0 AND unit_price_rupees > 0", name="ck_regular_order_line"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("regular_orders.id"), index=True)
    food_item_id: Mapped[int] = mapped_column(ForeignKey("food_items.id"))
    name: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[int]
    unit_price_rupees: Mapped[int]


class FoodInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(max_length=300)
    category: Category
    price_rupees: int = Field(gt=0, le=10000, strict=True)
    subscription_lunch: bool = False
    photo_base64: str | None = Field(default=None, max_length=((MAX_PHOTO_BYTES + 2) // 3) * 4)


class PublishInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_date: date
    menu_type: MenuType = "regular"
    item_ids: list[int] = Field(min_length=1, max_length=100)
    unavailable_ids: list[int] = Field(default_factory=list, max_length=100)


class CartLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    food_item_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=20, strict=True)


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_id: UUID
    service_date: date
    lines: list[CartLine] = Field(min_length=1, max_length=30)
    expected_total_rupees: int = Field(gt=0, strict=True)
    fulfillment: Literal["dine_in", "takeaway"]
    instructions: str = Field(default="", max_length=300)
    payment_method: Literal["counter", "razorpay"] = "counter"


def food_dict(row):
    return {key: getattr(row, key) for key in
            ("name", "description", "category", "price_rupees", "subscription_lunch", "photo_id")}


def save_photo(db, encoded):
    if encoded is None:
        return None
    try:
        raw = base64.b64decode(encoded, validate=True)
        if not raw or len(raw) > MAX_PHOTO_BYTES:
            raise ValueError
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PHOTO_PIXELS:
                raise ValueError
            picture = ImageOps.exif_transpose(image).convert("RGB")
            picture.thumbnail((1200, 1200))
            output = BytesIO()
            picture.save(output, format="JPEG", quality=85)
    except (binascii.Error, UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise HTTPException(422, "Choose a valid JPEG, PNG or WebP photo up to 2 MB and 16 megapixels.") from None
    photo = FoodPhoto(id=uuid4().hex, content=output.getvalue())
    db.add(photo)
    db.flush()
    return photo.id


def menu_items(db, menu):
    if not menu:
        return []
    rows = db.scalars(select(DailyMenuItem).where(DailyMenuItem.menu_id == menu.id)
                      .order_by(DailyMenuItem.id))
    return [dict(food_dict(row), id=row.food_item_id, available=row.available) for row in rows]


def menu_for(db, service_date, menu_type: MenuType, *, lock=False):
    query = select(DailyMenu).where(DailyMenu.service_date == service_date, DailyMenu.menu_type == menu_type)
    return db.scalar(query.with_for_update() if lock else query)


def active_menu_subscription(db, customer_id, today):
    return db.scalar(select(Subscription.id).where(
        Subscription.customer_id == customer_id,
        Subscription.confirmed_at.is_not(None),
        Subscription.starts_on <= today,
        Subscription.ends_on >= today,
        Subscription.refund_approved_at.is_(None),
        Subscription.refunded_at.is_(None),
    ).limit(1))


def customer_menu_items(db, menu):
    return [{key: value for key, value in item.items() if key != "subscription_lunch"}
            for item in menu_items(db, menu)]


def ordering_open(db, service_date):
    now = now_ist()
    return service_date == now.date() and now < service_window(service_date, timing_versions(db))[1]


@router.get("/admin/menu")
def admin_menu(service_date: date | None = None, menu_type: MenuType = "regular",
               account: Customer = Depends(admin_account),
               db: Session = Depends(database_session)):
    today = local_today()
    day = service_date or today
    menu = menu_for(db, day, menu_type)
    catalog = db.scalars(select(FoodItem).order_by(FoodItem.id))
    return {"admin": {"full_name": account.full_name}, "today": today, "service_date": day,
            "menu_type": menu_type, "catalog": [dict(food_dict(item), id=item.id) for item in catalog],
            "published": menu is not None, "items": menu_items(db, menu)}


@router.post("/admin/menu/items", status_code=201, dependencies=[Depends(allow_write)])
def create_item(data: FoodInput, account: Customer = Depends(admin_account),
                db: Session = Depends(database_session)):
    row = FoodItem(**data.model_dump(exclude={"photo_base64"}), photo_id=save_photo(db, data.photo_base64))
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "A food item already uses that name.") from None
    return dict(food_dict(row), id=row.id)


@router.post("/admin/menu/items/{item_id}", dependencies=[Depends(allow_write)])
def edit_item(item_id: int, data: FoodInput, account: Customer = Depends(admin_account),
              db: Session = Depends(database_session)):
    row = db.scalar(select(FoodItem).where(FoodItem.id == item_id).with_for_update())
    if not row:
        raise HTTPException(404, "Food item not found.")
    if "photo_base64" in data.model_fields_set:
        row.photo_id = save_photo(db, data.photo_base64)
    for key, value in data.model_dump(exclude={"photo_base64"}).items():
        setattr(row, key, value)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "A food item already uses that name.") from None
    return dict(food_dict(row), id=row.id)


@router.get("/menu/photos/{photo_id}")
def menu_photo(photo_id: str = Path(pattern=r"^[0-9a-f]{32}$"),
               account: Customer = Depends(current_account), db: Session = Depends(database_session)):
    if not account.is_admin:
        today = local_today()
        visible_types = ["regular"]
        if not account.is_staff and active_menu_subscription(db, account.id, today) is not None:
            visible_types.append("subscription")
        published = db.scalar(select(DailyMenuItem.id).join(DailyMenu).where(
            DailyMenu.service_date == today, DailyMenu.menu_type.in_(visible_types),
            DailyMenuItem.photo_id == photo_id).limit(1))
        if account.is_staff or published is None:
            raise HTTPException(404, "Food photo not found.")
    photo = db.get(FoodPhoto, photo_id)
    if photo is None:
        raise HTTPException(404, "Food photo not found.")
    return Response(content=photo.content, media_type="image/jpeg",
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/admin/menu/publish", dependencies=[Depends(allow_write)])
def publish_menu(data: PublishInput, account: Customer = Depends(admin_account),
                 db: Session = Depends(database_session)):
    if data.service_date < local_today():
        raise HTTPException(422, "Past menus cannot be republished.")
    selected = set(data.item_ids)
    unavailable = set(data.unavailable_ids)
    if len(selected) != len(data.item_ids) or not unavailable <= selected:
        raise HTTPException(422, "Choose valid unique catalog items.")
    menu = menu_for(db, data.service_date, data.menu_type, lock=True)
    catalog = list(db.scalars(select(FoodItem).where(FoodItem.id.in_(selected))
                              .order_by(FoodItem.id).with_for_update()))
    if len(catalog) != len(selected):
        raise HTTPException(404, "A selected food item no longer exists.")
    if not menu:
        menu = DailyMenu(service_date=data.service_date, menu_type=data.menu_type,
                         published_at=datetime.now(timezone.utc), published_by=account.id)
        db.add(menu)
        try:
            db.flush()
        except IntegrityError:
            raise HTTPException(409, "Menu changed. Reload and retry.") from None
    else:
        for row in db.scalars(select(DailyMenuItem).where(DailyMenuItem.menu_id == menu.id)):
            db.delete(row)
        db.flush()
        menu.published_at = datetime.now(timezone.utc)
        menu.published_by = account.id
    for item in catalog:
        snapshot = dict(food_dict(item), subscription_lunch=data.menu_type == "subscription")
        db.add(DailyMenuItem(menu_id=menu.id, food_item_id=item.id, **snapshot,
                             available=item.id not in unavailable))
    db.commit()
    return {"published": True, "service_date": menu.service_date, "menu_type": menu.menu_type,
            "items": menu_items(db, menu)}


@router.get("/customer/menu")
def customer_menu(account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    today = local_today()
    start, end = timing_for(today, timing_versions(db))
    menu = menu_for(db, today, "regular")
    result = {"customer": {"id": account.id, "full_name": account.full_name}, "today": today,
              "published": menu is not None, "items": customer_menu_items(db, menu),
              "service_time": start, "service_end": end,
              "ordering_open": ordering_open(db, today),
              "razorpay_available": gateway.available()}
    subscription_id = active_menu_subscription(db, account.id, today)
    subscription_menu = menu_for(db, today, "subscription") if subscription_id is not None else None
    if subscription_menu is not None:
        scheduled = db.scalar(select(MealBooking.id).where(
            MealBooking.subscription_id == subscription_id, MealBooking.service_date == today,
            MealBooking.skip_requested_at.is_(None), MealBooking.closed_at.is_(None),
            ~select(CreditEntry.id).where(CreditEntry.booking_id == MealBooking.id, CreditEntry.delta == 1).exists(),
        )) is not None
        result["subscription_meal"] = {"items": customer_menu_items(db, subscription_menu), "scheduled": scheduled}
    return result


def order_lines(db, order):
    rows = db.scalars(select(RegularOrderLine).where(RegularOrderLine.order_id == order.id)
                      .order_by(RegularOrderLine.id))
    return [{"food_item_id": row.food_item_id, "name": row.name, "quantity": row.quantity,
             "unit_price_rupees": row.unit_price_rupees} for row in rows]


def order_payment_status(order):
    status = "paid" if order.confirmed_at else "pending"
    if order.cancelled_at:
        status = "review" if order.confirmed_at else "cancelled"
    if order.refunded_at:
        status = "refunded"
    elif order.refund_approved_at:
        status = "refund_pending"
    return status


def describe_order(db, order):
    return {"id": order.id, "service_date": order.service_date, "created_at": order.created_at,
            "total_rupees": order.total_rupees, "payment_method": order.payment_method,
            "payment_status": order_payment_status(order),
            "confirmed_at": order.confirmed_at, "fulfillment": order.fulfillment,
            "instructions": order.instructions, "lines": order_lines(db, order)}


def checkout_result(db, order, allow_checkout=True):
    result = describe_order(db, order)
    if allow_checkout and order.payment_method == "razorpay" and not order.confirmed_at and not order.cancelled_at:
        result["checkout"] = gateway.checkout_options(order.razorpay_order_id, order.total_rupees * 100)
    return result


@router.post("/customer/orders", status_code=201, dependencies=[Depends(allow_write)])
def place_order(data: OrderInput, account: Customer = Depends(customer_account),
                db: Session = Depends(database_session)):
    db.execute(select(Customer.id).where(Customer.id == account.id).with_for_update())
    quantities = {line.food_item_id: line.quantity for line in data.lines}
    if len(quantities) != len(data.lines):
        raise HTTPException(422, "Use one cart line per food item.")
    previous = db.scalar(select(RegularOrder).where(RegularOrder.customer_id == account.id,
                         RegularOrder.request_id == str(data.request_id)))
    if previous:
        stored = {line["food_item_id"]: line["quantity"] for line in order_lines(db, previous)}
        if (stored != quantities or previous.service_date != data.service_date or
                previous.total_rupees != data.expected_total_rupees or
                previous.payment_method != data.payment_method or
                previous.fulfillment != data.fulfillment or previous.instructions != data.instructions):
            raise HTTPException(409, "This checkout request already contains a different cart.")
        # A repeated create must not reopen checkout without checking provider state.
        return checkout_result(db, previous, allow_checkout=False)
    if data.service_date != local_today():
        raise HTTPException(422, "Order from today's published menu.")
    if not ordering_open(db, data.service_date):
        raise HTTPException(409, "Today's regular food ordering window has closed.")
    menu = menu_for(db, data.service_date, "regular", lock=True)
    if not menu:
        raise HTTPException(409, "Today's regular menu is not published.")
    items = {item["id"]: item for item in menu_items(db, menu) if item["available"]}
    if not quantities.keys() <= items.keys():
        raise HTTPException(409, "A cart item is unavailable. Refresh the menu.")
    total = sum(items[item_id]["price_rupees"] * quantity for item_id, quantity in quantities.items())
    if total != data.expected_total_rupees:
        raise HTTPException(409, "Menu pricing changed. Refresh your cart.")
    order = RegularOrder(customer_id=account.id, request_id=str(data.request_id),
                         service_date=data.service_date, created_at=datetime.now(timezone.utc),
                         fulfillment=data.fulfillment, instructions=data.instructions, total_rupees=total,
                         payment_method=data.payment_method)
    if data.payment_method == "razorpay":
        order.razorpay_order_id = gateway.create_order(total * 100)
    db.add(order)
    db.flush()
    for item_id, quantity in quantities.items():
        item = items[item_id]
        db.add(RegularOrderLine(order_id=order.id, food_item_id=item_id, name=item["name"],
                                quantity=quantity, unit_price_rupees=item["price_rupees"]))
    db.commit()
    return checkout_result(db, order, allow_checkout=ordering_open(db, order.service_date))


def owned_online_order(order_id, account, db):
    row = db.scalar(select(RegularOrder).where(RegularOrder.id == order_id,
                    RegularOrder.customer_id == account.id).with_for_update())
    if not row:
        raise HTTPException(404, "Order not found.")
    if row.payment_method != "razorpay" or not row.razorpay_order_id:
        raise HTTPException(409, "This order uses counter payment.")
    return row


def record_order_payment(db, row, payment_id):
    row.razorpay_payment_id = payment_id
    row.confirmed_at = datetime.now(timezone.utc)
    from .notifications import regular_payment_notice
    regular_payment_notice(db, row)
    db.commit()


@router.post("/customer/orders/{order_id}/cancel", dependencies=[Depends(allow_write)])
def cancel_order(order_id: int, account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    row = db.scalar(select(RegularOrder).where(RegularOrder.id == order_id,
                    RegularOrder.customer_id == account.id).with_for_update())
    if not row:
        raise HTTPException(404, "Order not found.")
    if row.confirmed_at:
        raise HTTPException(409, "Paid orders require administrator refund review.")
    if not row.cancelled_at:
        if row.payment_method == "razorpay":
            payment_id = gateway.reconcile_order(row.razorpay_order_id, row.total_rupees * 100, allow_capture=False)
            if payment_id:
                record_order_payment(db, row, payment_id)
                raise HTTPException(409, "Payment was captured. Request administrator refund review.")
        row.cancelled_at = datetime.now(timezone.utc)
        db.commit()
    return describe_order(db, row)


@router.post("/customer/orders/{order_id}/verify-payment", dependencies=[Depends(allow_write)])
def verify_order(order_id: int, data: VerifyPayment, account: Customer = Depends(customer_account),
                 db: Session = Depends(database_session)):
    row = owned_online_order(order_id, account, db)
    if data.razorpay_order_id != row.razorpay_order_id:
        raise HTTPException(400, "Payment order does not match.")
    gateway.verify_signature(row.razorpay_order_id, data.razorpay_payment_id, data.razorpay_signature)
    if row.confirmed_at:
        if row.razorpay_payment_id != data.razorpay_payment_id:
            raise HTTPException(409, "Order already paid.")
    else:
        payment_id = gateway.captured_payment(
            row.razorpay_order_id, data.razorpay_payment_id, row.total_rupees * 100,
            allow_capture=not row.cancelled_at and ordering_open(db, row.service_date))
        record_order_payment(db, row, payment_id)
    return describe_order(db, row)


@router.post("/customer/orders/{order_id}/resume-payment", dependencies=[Depends(allow_write)])
def resume_order(order_id: int, account: Customer = Depends(customer_account),
                 db: Session = Depends(database_session)):
    row = owned_online_order(order_id, account, db)
    if not row.confirmed_at:
        payment_id = gateway.reconcile_order(row.razorpay_order_id, row.total_rupees * 100,
                                             allow_capture=not row.cancelled_at and ordering_open(db, row.service_date))
        if payment_id:
            record_order_payment(db, row, payment_id)
    return checkout_result(db, row, allow_checkout=ordering_open(db, row.service_date))


@router.get("/admin/food-orders")
def admin_orders(account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    rows = db.execute(select(RegularOrder, Customer.full_name).join(Customer, Customer.id == RegularOrder.customer_id)
                      .order_by(RegularOrder.id.desc()))
    today = local_today()
    return {"admin": {"full_name": account.full_name}, "today": today, "ordering_open": ordering_open(db, today),
            "orders": [dict(describe_order(db, row), customer_name=name) for row, name in rows]}


@router.post("/admin/food-orders/{order_id}/confirm", dependencies=[Depends(allow_write)])
def confirm_order(order_id: int, account: Customer = Depends(admin_account), db: Session = Depends(database_session)):
    row = db.scalar(select(RegularOrder).where(RegularOrder.id == order_id).with_for_update())
    if not row:
        raise HTTPException(404, "Order not found.")
    if row.payment_method != "counter":
        raise HTTPException(409, "Online payments require gateway verification.")
    if not row.confirmed_at:
        if row.cancelled_at:
            raise HTTPException(409, "This order has been cancelled.")
        if not ordering_open(db, row.service_date):
            raise HTTPException(409, "This order's payment window has closed.")
        row.confirmed_at = datetime.now(timezone.utc)
        row.confirmed_by = account.id
        from .notifications import regular_payment_notice
        regular_payment_notice(db, row)
        db.commit()
    return describe_order(db, row)


@router.get("/customer/history")
def history(account: Customer = Depends(customer_account), db: Session = Depends(database_session)):
    from .staff import attendance_for, customer_task_state
    now = now_ist()
    bookings = db.scalars(select(MealBooking).join(Subscription).where(Subscription.customer_id == account.id)
                          .order_by(MealBooking.service_date.desc(), MealBooking.id.desc()))
    ledger = []
    for booking in bookings:
        entries = {entry.delta: entry for entry in db.scalars(select(CreditEntry)
                   .where(CreditEntry.booking_id == booking.id))}
        attendance = attendance_for(db, booking.id)
        ledger.append({"id": booking.id, "date": booking.service_date,
                       "status": day_status(booking, entries, now), "credit_delta": sum(entries),
                       "skip_requested_at": aware(booking.skip_requested_at) if booking.skip_requested_at else None,
                       "corrected": 1 in entries, "service_mode": booking.service_mode,
                       "attendance_verified_at": aware(attendance.verified_at) if attendance else None,
                       **customer_task_state(db, "booking", booking.id)})
    orders = []
    for row in db.scalars(select(RegularOrder).where(RegularOrder.customer_id == account.id)
                          .order_by(RegularOrder.id.desc())):
        task = customer_task_state(db, "order", row.id)
        if row.cancelled_at or row.refund_approved_at:
            task["pickup_code"] = None
        orders.append(dict(describe_order(db, row), **task))
    return {"customer": {"id": account.id, "full_name": account.full_name}, "today": now.date(),
            "ordering_open": ordering_open(db, now.date()),
            "meals": ledger, "orders": orders}
