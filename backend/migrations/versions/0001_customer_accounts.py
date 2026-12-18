"""Customer accounts and revocable customer sessions."""
from alembic import op
import sqlalchemy as sa

revision = "0001_customer_accounts"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("customers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("mobile", sa.String(13), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(192), nullable=False))
    op.create_table("customer_sessions",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_customer_sessions_customer_id", "customer_sessions", ["customer_id"])
    op.create_index("ix_customer_sessions_expires_at", "customer_sessions", ["expires_at"])


def downgrade():
    op.drop_table("customer_sessions")
    op.drop_table("customers")
