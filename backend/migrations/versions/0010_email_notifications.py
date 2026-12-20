"""Verified customer email preferences and notification email outbox."""
from alembic import op
import sqlalchemy as sa

revision = "0010_email_notifications"
down_revision = "0009_customer_completion"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("customers", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.add_column("customers", sa.Column("email_notifications_since", sa.DateTime(timezone=True)))
    op.create_table(
        "email_verifications",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_email_verifications_customer_id", "email_verifications", ["customer_id"])
    op.create_index("ix_email_verifications_expires_at", "email_verifications", ["expires_at"])
    op.create_table(
        "notification_emails",
        sa.Column("notification_id", sa.Integer(), sa.ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("recipient", sa.String(254), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('pending', 'sent', 'failed', 'cancelled')", name="ck_notification_email_status"),
        sa.CheckConstraint("attempts >= 0", name="ck_notification_email_attempts"),
    )
    op.create_index("ix_notification_emails_next_attempt_at", "notification_emails", ["next_attempt_at"])


def downgrade():
    op.drop_table("notification_emails")
    op.drop_table("email_verifications")
    op.drop_column("customers", "email_notifications_since")
    op.drop_column("customers", "email_verified_at")
