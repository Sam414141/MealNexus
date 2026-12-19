"""Add rolling lunch bookings and the credit transaction ledger."""
from alembic import op
import sqlalchemy as sa

revision = "0005_meal_calendar"
down_revision = "0004_razorpay_payments"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "meal_bookings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("subscriptions.id"), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("service_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("skip_requested_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("subscription_id", "service_date", name="uq_meal_booking_day"),
    )
    op.create_index("ix_meal_bookings_subscription_id", "meal_bookings", ["subscription_id"])
    op.create_index("ix_meal_bookings_service_date", "meal_bookings", ["service_date"])
    op.create_table(
        "credit_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("booking_id", sa.Integer(), sa.ForeignKey("meal_bookings.id"), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("admin_id", sa.Integer(), sa.ForeignKey("customers.id")),
        sa.Column("reason", sa.String(500)),
        sa.UniqueConstraint("booking_id", "delta", name="uq_credit_booking_delta"),
        sa.CheckConstraint(
            "(delta = -1 AND admin_id IS NULL AND reason IS NULL) OR "
            "(delta = 1 AND admin_id IS NOT NULL AND reason IS NOT NULL)",
            name="ck_credit_entry_kind",
        ),
    )
    op.create_index("ix_credit_entries_booking_id", "credit_entries", ["booking_id"])


def downgrade():
    op.drop_table("credit_entries")
    op.drop_table("meal_bookings")
