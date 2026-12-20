"""TLS-only SMTP transport shared by recovery, verification and notifications."""
import re
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit

from . import config


def valid_address(value):
    return bool(re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", value or ""))


def safe_origin():
    try:
        origin = urlsplit(config.PASSWORD_RESET_ORIGIN)
        origin.port  # Reject invalid ports as well as malformed origins.
    except ValueError:
        return False
    secure = origin.scheme == "https" or (
        origin.scheme == "http" and origin.hostname in ("localhost", "127.0.0.1"))
    return bool(secure and origin.hostname and not origin.username and not origin.password
                and origin.path in ("", "/") and not origin.query and not origin.fragment)


def available():
    return bool(config.SMTP_HOST and valid_address(config.SMTP_FROM)
                and config.SMTP_SECURITY in ("ssl", "starttls")
                and 1 <= config.SMTP_PORT <= 65535
                and bool(config.SMTP_USERNAME) == bool(config.SMTP_PASSWORD)
                and safe_origin())


def sender_domain():
    return config.SMTP_FROM.rsplit("@", 1)[-1]


def link(path):
    if not safe_origin() or not path.startswith("/"):
        raise ValueError("Email link origin unavailable.")
    return config.PASSWORD_RESET_ORIGIN.rstrip("/") + path


def send(email, subject, body, *, message_id=None):
    if not available() or not valid_address(email):
        raise ValueError("SMTP configuration or recipient unavailable.")
    message = EmailMessage()
    message["From"] = config.SMTP_FROM
    message["To"] = email
    message["Subject"] = subject
    if message_id:
        message["Message-ID"] = message_id
    message.set_content(body)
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
        refused = smtp.send_message(message, to_addrs=[email])
        if refused:
            raise smtplib.SMTPException("SMTP recipient refused.")
