from alembic import context

from app.config import DATABASE_URL
from app.database import Base, engine
# Import all model modules so their tables are registered in Alembic's metadata.
from app import accounts, subscriptions, meals, food, staff, admin  # noqa: F401
from app import self_service, notifications, email_notifications, refunds  # noqa: F401

if context.is_offline_mode():
    context.configure(url=DATABASE_URL, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
