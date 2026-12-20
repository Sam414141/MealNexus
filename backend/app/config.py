import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(BACKEND_DIR / "razorpay-keys.env")
load_dotenv(BACKEND_DIR / ".env.smtp-local")

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
MEAL_SERVICE_TIME = os.getenv("MEAL_SERVICE_TIME", "13:00")
MEAL_SCHEDULER_ENABLED = os.getenv("MEAL_SCHEDULER_ENABLED", "0") == "1"

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://mealnexus@localhost:5432/mealnexus"
)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

# Optional password recovery transport. Credentials stay in the ignored .env.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls")
try:
    SMTP_PORT = int(os.getenv("SMTP_PORT", "465" if SMTP_SECURITY == "ssl" else "587"))
except ValueError:
    SMTP_PORT = 0
SMTP_FROM = os.getenv("SMTP_FROM", "")
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
PASSWORD_RESET_ORIGIN = os.getenv("PASSWORD_RESET_ORIGIN", "http://localhost:5173")
EMAIL_NOTIFICATIONS_ENABLED = os.getenv("EMAIL_NOTIFICATIONS_ENABLED", "0") == "1"
