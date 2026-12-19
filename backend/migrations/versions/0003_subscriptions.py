"""Track counter-paid lunch plan reservations."""
from alembic import op
import sqlalchemy as sa

revision = "0003_subscriptions"
down_revision = "0002_admin_access"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("subscriptions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("plan_name", sa.String(64), nullable=False),
        sa.Column("price_rupees", sa.Integer, nullable=False),
        sa.Column("credits", sa.Integer, nullable=False),
        sa.Column("starts_on", sa.Date, nullable=False),
        sa.Column("ends_on", sa.Date, nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("confirmed_by", sa.Integer, sa.ForeignKey("customers.id")))
    op.create_index("ix_subscriptions_customer_id", "subscriptions", ["customer_id"])


def downgrade():
    op.drop_table("subscriptions")
