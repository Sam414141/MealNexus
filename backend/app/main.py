import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .config import CORS_ORIGINS, MEAL_SCHEDULER_ENABLED
from .database import check_database, engine
from .accounts import router
from .subscriptions import router as subscriptions_router
from .meals import router as meals_router, scheduler_tick
from .food import router as food_router
from .staff import router as staff_router
from .admin import router as admin_router
from .self_service import router as self_service_router
from .notifications import router as notifications_router
from .email_notifications import router as email_router, email_tick, delivery_available
from .refunds import router as refunds_router


async def schedule_lunches(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(scheduler_tick)
        except Exception:
            logging.getLogger(__name__).error("Meal scheduling tick failed; retrying.")
        try:
            await asyncio.wait_for(stop.wait(), timeout=30)
        except TimeoutError:
            pass


async def send_notification_emails(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(email_tick)
        except Exception:
            logging.getLogger(__name__).error("Notification email worker failed; retrying.")
        try:
            await asyncio.wait_for(stop.wait(), timeout=15)
        except TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = asyncio.Event()
    tasks = []
    if MEAL_SCHEDULER_ENABLED:
        tasks.append(asyncio.create_task(schedule_lunches(stop)))
    if delivery_available():
        tasks.append(asyncio.create_task(send_notification_emails(stop)))
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(*tasks)
        engine.dispose()


app = FastAPI(title="MealNexus API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Accept", "Content-Type", "X-MealNexus-Client"],
)
app.include_router(router)
app.include_router(subscriptions_router)
app.include_router(meals_router)
app.include_router(food_router)
app.include_router(staff_router)
app.include_router(admin_router)
app.include_router(self_service_router)
app.include_router(notifications_router)
app.include_router(email_router)
app.include_router(refunds_router)


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return JSONResponse(status_code=422, content={"detail": "Check the entered fields."})


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/health/database", responses={503: {"description": "Database unavailable"}})
def database_health():
    try:
        check_database()
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok"}
