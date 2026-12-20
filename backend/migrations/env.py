from alembic import context

from app.config import DATABASE_URL
from app.database import Base, engine
from app import accounts  # Register customer and session metadata for Alembic.
from app import subscriptions
from app import meals
from app import food
from app import staff
from app import admin
from app import self_service
from app import notifications
from app import email_notifications

if context.is_offline_mode():
    context.configure(url=DATABASE_URL, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
