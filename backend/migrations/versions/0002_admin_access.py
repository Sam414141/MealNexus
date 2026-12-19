"""Support email-only administrator accounts."""
from alembic import op
import sqlalchemy as sa

revision = "0002_admin_access"
down_revision = "0001_customer_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("customers", sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column("customers", "mobile", nullable=True)


def downgrade():
    # Requires an operator to resolve email-only accounts before reverting.
    op.alter_column("customers", "mobile", nullable=False)
    op.drop_column("customers", "is_admin")
