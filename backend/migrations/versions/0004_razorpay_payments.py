"""Store the payment method and unique Razorpay references."""
from alembic import op
import sqlalchemy as sa

revision = "0004_razorpay_payments"
down_revision = "0003_subscriptions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("subscriptions", sa.Column("payment_method", sa.String(16), nullable=False, server_default="counter"))
    op.add_column("subscriptions", sa.Column("razorpay_order_id", sa.String(96)))
    op.add_column("subscriptions", sa.Column("razorpay_payment_id", sa.String(96)))
    op.create_unique_constraint("uq_subscriptions_razorpay_order", "subscriptions", ["razorpay_order_id"])
    op.create_unique_constraint("uq_subscriptions_razorpay_payment", "subscriptions", ["razorpay_payment_id"])


def downgrade():
    op.drop_constraint("uq_subscriptions_razorpay_payment", "subscriptions", type_="unique")
    op.drop_constraint("uq_subscriptions_razorpay_order", "subscriptions", type_="unique")
    op.drop_column("subscriptions", "razorpay_payment_id")
    op.drop_column("subscriptions", "razorpay_order_id")
    op.drop_column("subscriptions", "payment_method")
