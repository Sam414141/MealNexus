import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(BACKEND_DIR / "razorpay-keys.env")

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
