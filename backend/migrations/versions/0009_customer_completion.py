"""Customer profile, durable in-app notifications and recovery tokens."""
from alembic import op
import sqlalchemy as sa

revision = "0009_customer_completion"
down_revision = "0008_admin_controls"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("customers", sa.Column("delivery_address", sa.String(350)))
    op.add_column("customers", sa.Column("delivery_locality", sa.String(120)))
    op.add_column("customers", sa.Column("delivery_pincode", sa.String(6)))
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_key", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("customer_id", "event_key", name="uq_notification_event"),
    )
    op.create_index("ix_notifications_customer_id", "notifications", ["customer_id"])
    op.create_table(
        "password_resets",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_password_resets_customer_id", "password_resets", ["customer_id"])
    op.create_index("ix_password_resets_expires_at", "password_resets", ["expires_at"])


def downgrade():
    op.drop_table("password_resets")
    op.drop_table("notifications")
    op.drop_column("customers", "delivery_pincode")
    op.drop_column("customers", "delivery_locality")
    op.drop_column("customers", "delivery_address")
