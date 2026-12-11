"""Provision the Windows development database using a local password dialog."""

import secrets
from pathlib import Path
from tkinter import Tk, messagebox, simpledialog

import psycopg
from dotenv import dotenv_values, set_key
from psycopg import sql
from sqlalchemy.engine import URL, make_url


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
ROLE = DATABASE = "mealnexus"
LOCAL = {"host": "localhost", "port": 5432, "connect_timeout": 5}


def provision(window, admin_password):
    with psycopg.connect(**LOCAL, user="postgres", dbname="postgres",
                         password=admin_password, autocommit=True) as admin:
        role_exists = admin.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s", (ROLE,)
        ).fetchone()
        settings = dotenv_values(ENV_FILE)
        url = make_url(settings.get("DATABASE_URL") or "postgresql://")
        if role_exists:
            password = url.password if url.username == ROLE else None
            password = password or settings.get("PGPASSWORD")
            if not password:
                password = simpledialog.askstring(
                    "Existing MealNexus role",
                    "The mealnexus role already exists. Enter its current password.",
                    show="*", parent=window,
                )
            if not password:
                return False
            with psycopg.connect(**LOCAL, user=ROLE, dbname="postgres", password=password):
                pass
        else:
            password = secrets.token_urlsafe(32)
            verifier = admin.pgconn.encrypt_password(
                password.encode(), ROLE.encode(), b"scram-sha-256"
            ).decode()
            admin.execute(sql.SQL("CREATE ROLE mealnexus LOGIN PASSWORD {}").format(
                sql.Literal(verifier)
            ))
            # Keep the new role usable even if database creation needs a retry.
            save_connection(password)
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DATABASE,)).fetchone():
            admin.execute("CREATE DATABASE mealnexus OWNER mealnexus")
    with psycopg.connect(**LOCAL, user=ROLE, dbname=DATABASE, password=password) as db:
        db.execute("SELECT 1").fetchone()
    save_connection(password)
    return True


def save_connection(password):
    url = URL.create("postgresql+psycopg", ROLE, password, "localhost", 5432, DATABASE)
    set_key(ENV_FILE, "DATABASE_URL", url.render_as_string(hide_password=False))


def main():
    window = Tk()
    window.withdraw()
    window.attributes("-topmost", True)
    try:
        while True:
            password = simpledialog.askstring(
                "MealNexus · Local PostgreSQL setup",
                "Enter the postgres administrator password for localhost:5432.",
                show="*", parent=window,
            )
            if not password:
                return
            try:
                if provision(window, password):
                    messagebox.showinfo("MealNexus", "Database connection verified. You can close this dialog.", parent=window)
                return
            except psycopg.OperationalError as error:
                if "password authentication failed" in str(error):
                    message = "PostgreSQL rejected the password. Check the role named in the prompt."
                else:
                    message = "The local PostgreSQL connection failed. Check the service and role access."
                if not messagebox.askretrycancel("MealNexus", message, parent=window):
                    return
    finally:
        window.destroy()


if __name__ == "__main__":
    main()
