"""Keep unpaid order cancellations and exceptional refund review records."""
from alembic import op
import sqlalchemy as sa

revision = "0016_order_refund_reviews"
down_revision = "0015_food_photos"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("regular_orders", sa.Column("cancelled_at", sa.DateTime(timezone=True)))
    for table in ("regular_orders", "subscriptions"):
        op.add_column(table, sa.Column("refund_approved_at", sa.DateTime(timezone=True)))
        op.add_column(table, sa.Column("refunded_at", sa.DateTime(timezone=True)))
    op.add_column("subscription_payment_requests", sa.Column("refunded_at", sa.DateTime(timezone=True)))
    op.create_table(
        "refund_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("regular_orders.id")),
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("subscriptions.id")),
        sa.Column("payment_request_id", sa.Integer(), sa.ForeignKey("subscription_payment_requests.id")),
        sa.Column("amount_rupees", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("customers.id")),
        sa.Column("decision_reason", sa.String(500)),
        sa.Column("settled_at", sa.DateTime(timezone=True)),
        sa.Column("settled_by", sa.Integer(), sa.ForeignKey("customers.id")),
        sa.Column("refund_reference", sa.String(96)),
        sa.UniqueConstraint("refund_reference", name="uq_refund_reference"),
        sa.UniqueConstraint("order_id", name="uq_refund_order"),
        sa.UniqueConstraint("subscription_id", name="uq_refund_subscription"),
        sa.UniqueConstraint("payment_request_id", name="uq_refund_payment_request"),
        sa.CheckConstraint("(CASE WHEN order_id IS NULL THEN 0 ELSE 1 END + "
                           "CASE WHEN subscription_id IS NULL THEN 0 ELSE 1 END + "
                           "CASE WHEN payment_request_id IS NULL THEN 0 ELSE 1 END) = 1", name="ck_refund_source"),
        sa.CheckConstraint("amount_rupees > 0", name="ck_refund_amount"),
        sa.CheckConstraint("status IN ('pending','rejected','approved','refunded')", name="ck_refund_status"),
        sa.CheckConstraint("(status = 'pending' AND reviewed_at IS NULL AND reviewed_by IS NULL AND decision_reason IS NULL) OR "
                           "(status <> 'pending' AND reviewed_at IS NOT NULL AND reviewed_by IS NOT NULL AND decision_reason IS NOT NULL)",
                           name="ck_refund_review_fields"),
        sa.CheckConstraint("(status = 'refunded' AND settled_at IS NOT NULL AND settled_by IS NOT NULL AND refund_reference IS NOT NULL) OR "
                           "(status <> 'refunded' AND settled_at IS NULL AND settled_by IS NULL AND refund_reference IS NULL)",
                           name="ck_refund_settlement_fields"),
    )
    op.create_index("ix_refund_requests_customer_id", "refund_requests", ["customer_id"])


def downgrade():
    op.drop_index("ix_refund_requests_customer_id", table_name="refund_requests")
    op.drop_table("refund_requests")
    op.drop_column("subscription_payment_requests", "refunded_at")
    for table in ("subscriptions", "regular_orders"):
        op.drop_column(table, "refunded_at")
        op.drop_column(table, "refund_approved_at")
    op.drop_column("regular_orders", "cancelled_at")
