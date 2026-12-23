"""Razorpay Test Mode REST client. Never expose gateway error bodies or secrets."""
import base64
import hashlib
import hmac
import json
import re
import secrets
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import HTTPException

from .config import RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def available():
    return RAZORPAY_KEY_ID.startswith("rzp_test_") and bool(RAZORPAY_KEY_SECRET)


def require_test_mode():
    if not available():
        raise HTTPException(503, "Razorpay Test Mode is not configured.")


def request(path, payload=None):
    require_test_mode()
    credential = base64.b64encode(f"{RAZORPAY_KEY_ID}:{RAZORPAY_KEY_SECRET}".encode()).decode()
    req = Request(
        "https://api.razorpay.com/v1/" + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": f"Basic {credential}", "Content-Type": "application/json"},
    )
    try:
        with build_opener(NoRedirect()).open(req, timeout=12) as response:
            result = json.load(response)
    except (URLError, OSError, ValueError):
        raise HTTPException(502, "Razorpay could not confirm the request. Please check the payment status and try again.") from None
    if not isinstance(result, dict):
        raise HTTPException(502, "Unexpected Razorpay response.")
    return result


def create_order(amount):
    order = request("orders", {
        "amount": amount, "currency": "INR", "partial_payment": False,
        "receipt": "mn_" + secrets.token_hex(16),
    })
    if (not re.fullmatch(r"order_[A-Za-z0-9]{1,80}", str(order.get("id", ""))) or
            order.get("amount") != amount or order.get("currency") != "INR" or
            order.get("status") != "created"):
        raise HTTPException(502, "Unexpected Razorpay order response.")
    return order["id"]


def checkout_options(order_id, amount):
    require_test_mode()
    return {"key": RAZORPAY_KEY_ID, "order_id": order_id, "amount": amount, "currency": "INR"}


def verify_signature(order_id, payment_id, signature):
    require_test_mode()
    expected = hmac.new(
        RAZORPAY_KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(400, "Invalid payment signature.")


def check_payment(payment, order_id, payment_id, amount):
    if (payment.get("id") != payment_id or payment.get("order_id") != order_id or
            payment.get("amount") != amount or payment.get("currency") != "INR" or
            payment.get("amount_refunded") != 0):
        raise HTTPException(409, "Payment details require review.")


def captured_payment(order_id, payment_id, amount, *, allow_capture=True):
    payment = request(f"payments/{payment_id}")
    check_payment(payment, order_id, payment_id, amount)
    if payment.get("status") == "authorized":
        if not allow_capture:
            raise HTTPException(409, "This purchase is no longer eligible for payment capture.")
        try:
            payment = request(f"payments/{payment_id}/capture", {"amount": amount, "currency": "INR"})
        except HTTPException:
            # Auto-capture may have completed while the capture request was in flight.
            payment = request(f"payments/{payment_id}")
        check_payment(payment, order_id, payment_id, amount)
    if payment.get("status") != "captured" or payment.get("captured") is not True:
        raise HTTPException(409, "Payment is not captured yet. Check its status before retrying.")
    return payment_id


def reconcile_order(order_id, amount, *, allow_capture=True):
    result = request(f"orders/{order_id}/payments")
    items = result.get("items")
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise HTTPException(502, "Unexpected Razorpay payment history.")
    for status in ("captured", "authorized"):
        for payment in items:
            if payment.get("status") == status:
                payment_id = payment.get("id")
                if not isinstance(payment_id, str) or not re.fullmatch(r"pay_[A-Za-z0-9]{1,80}", payment_id):
                    raise HTTPException(502, "Unexpected Razorpay payment reference.")
                return captured_payment(order_id, payment_id, amount, allow_capture=allow_capture)
    # An order might have a delayed callback or a previously refunded payment.
    order = request(f"orders/{order_id}")
    if (order.get("id") != order_id or order.get("amount") != amount or
            order.get("currency") != "INR" or order.get("status") not in ("created", "attempted") or
            order.get("amount_paid") != 0 or any(item.get("status") != "failed" for item in items)):
        raise HTTPException(409, "Payment is being processed or requires review. Check again before retrying.")
    return None


def verify_processed_refund(payment_id, refund_id, amount):
    require_test_mode()
    if (not isinstance(payment_id, str) or not re.fullmatch(r"pay_[A-Za-z0-9]{1,80}", payment_id) or
            not re.fullmatch(r"rfnd_[A-Za-z0-9]{1,80}", refund_id)):
        raise HTTPException(422, "Enter a valid Razorpay Test Mode refund reference.")
    refund = request(f"payments/{payment_id}/refunds/{refund_id}")
    if (refund.get("id") != refund_id or refund.get("payment_id") != payment_id or
            refund.get("amount") != amount or refund.get("currency") != "INR" or refund.get("status") != "processed"):
        raise HTTPException(409, "A processed full refund for this payment is required.")
