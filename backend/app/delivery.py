"""Demo tiffin delivery eligibility and customer address snapshots."""
import re
from datetime import datetime
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, ForeignKey, String, select
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


ServiceMode = Literal["dine_in", "takeaway", "tiffin"]


class DeliveryPincode(Base):
    __tablename__ = "delivery_pincodes"
    pincode: Mapped[str] = mapped_column(String(6), primary_key=True)
    enabled: Mapped[bool]
    updated_by: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DeliveryPincodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")
    enabled: bool


def pincode_enabled(db, pincode, *, lock=False):
    if not pincode:
        return False
    query = select(DeliveryPincode.enabled).where(DeliveryPincode.pincode == pincode)
    if lock:
        query = query.with_for_update(read=True)
    return db.scalar(query) is True


def delivery_profile(db, customer, *, lock=False):
    address, locality, pincode = (customer.delivery_address, customer.delivery_locality, customer.delivery_pincode)
    if not address or not locality or not re.fullmatch(r"[1-9][0-9]{5}", pincode or ""):
        return {"eligible": False, "address": None, "pincode": None,
                "reason": "Save a complete delivery address and PIN code in Profile."}
    full_address = f"{address}, {locality} - {pincode}"
    eligible = pincode_enabled(db, pincode, lock=lock)
    return {"eligible": eligible, "address": full_address, "pincode": pincode,
            "reason": None if eligible else "Tiffin delivery is unavailable for your PIN code."}


def select_delivery(db, customer, mode):
    if mode != "tiffin":
        return None, None
    delivery = delivery_profile(db, customer, lock=True)
    if not delivery["eligible"]:
        raise HTTPException(409, delivery["reason"])
    return delivery["address"], delivery["pincode"]
