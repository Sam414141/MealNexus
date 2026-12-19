from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase

from .config import DATABASE_URL


class Base(DeclarativeBase):
    pass


engine = create_engine(
    DATABASE_URL, pool_pre_ping=True, pool_timeout=3, hide_parameters=True, connect_args={"connect_timeout": 3}
)


def check_database() -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()
