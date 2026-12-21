"""Finalized lunch timings and effective-dated schedule changes."""
from alembic import op
import sqlalchemy as sa

revision = "0011_meal_timings"
down_revision = "0010_email_notifications"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "meal_timings",
        sa.Column("effective_on", sa.Date(), primary_key=True),
        sa.Column("starts_at", sa.String(5), nullable=False),
        sa.Column("ends_at", sa.String(5), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("starts_at >= '03:00' AND ends_at > starts_at", name="ck_meal_timing_range"),
    )
    op.add_column("meal_bookings", sa.Column("service_end_at", sa.DateTime(timezone=True)))
    # Only shift bookings whose cancellation window is still open under both policies.
    # Preserve settled and historical booking timestamps and all existing skips/credits.
    op.execute(sa.text("""
        UPDATE meal_bookings AS booking
        SET service_at = (booking.service_date + TIME '13:00') AT TIME ZONE 'Asia/Kolkata',
            service_end_at = (booking.service_date + TIME '15:00') AT TIME ZONE 'Asia/Kolkata',
            cutoff_at = (booking.service_date + TIME '11:00') AT TIME ZONE 'Asia/Kolkata'
        WHERE booking.closed_at IS NULL
          AND booking.service_date >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date
          AND booking.cutoff_at >= CURRENT_TIMESTAMP
          AND (booking.service_date + TIME '11:00') AT TIME ZONE 'Asia/Kolkata' >= CURRENT_TIMESTAMP
          AND NOT EXISTS (SELECT 1 FROM credit_entries AS credit WHERE credit.booking_id = booking.id)
          AND NOT EXISTS (SELECT 1 FROM notifications AS notice
                          WHERE notice.event_key = 'booking:' || CAST(booking.id AS text) || :reminder_suffix)
    """).bindparams(reminder_suffix=":reminder"))


def downgrade():
    # Keep recorded service/cutoff snapshots so ledger and skip evidence stays intact.
    op.drop_column("meal_bookings", "service_end_at")
    op.drop_table("meal_timings")
