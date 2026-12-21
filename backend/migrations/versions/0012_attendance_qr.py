"""Short-lived session-bound attendance passes."""
from alembic import op
import sqlalchemy as sa

revision = "0012_attendance_qr"
down_revision = "0011_meal_timings"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "attendance_passes",
        sa.Column("booking_id", sa.Integer(), sa.ForeignKey("meal_bookings.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("session_digest", sa.String(64), sa.ForeignKey("customer_sessions.digest", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("digest", name="uq_attendance_pass_digest"),
    )
    op.create_index("ix_attendance_passes_session_digest", "attendance_passes", ["session_digest"])


def downgrade():
    op.drop_table("attendance_passes")
