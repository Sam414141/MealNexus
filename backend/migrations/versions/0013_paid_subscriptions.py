"""Store unpaid checkout requests separately from confirmed subscriptions."""
from alembic import op
import sqlalchemy as sa

revision = "0013_paid_subscriptions"
down_revision = "0012_attendance_qr"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "subscription_payment_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("plan_name", sa.String(64), nullable=False),
        sa.Column("price_rupees", sa.Integer(), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("payment_method", sa.String(16), nullable=False),
        sa.Column("razorpay_order_id", sa.String(96)),
        sa.Column("razorpay_payment_id", sa.String(96)),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("subscriptions.id")),
        sa.UniqueConstraint("razorpay_order_id", name="uq_subscription_request_order"),
        sa.UniqueConstraint("razorpay_payment_id", name="uq_subscription_request_payment"),
        sa.UniqueConstraint("subscription_id", name="uq_subscription_request_subscription"),
    )
    op.create_index("ix_subscription_payment_requests_customer_id", "subscription_payment_requests", ["customer_id"])
    op.execute("""INSERT INTO subscription_payment_requests
        (id,customer_id,plan_name,price_rupees,credits,starts_on,ends_on,payment_method,
         razorpay_order_id,razorpay_payment_id,paid_at,subscription_id)
        SELECT id,customer_id,plan_name,price_rupees,credits,starts_on,ends_on,payment_method,
               razorpay_order_id,razorpay_payment_id,confirmed_at,CASE WHEN confirmed_at IS NOT NULL THEN id END
        FROM subscriptions""")
    op.execute("""SELECT setval(pg_get_serial_sequence('subscription_payment_requests','id'),
        COALESCE(MAX(id), 1), COUNT(*) > 0) FROM subscription_payment_requests""")
    # Foreign keys prevent removal if any unexpected unpaid booking exists; the migration then rolls back.
    op.execute("DELETE FROM subscriptions WHERE confirmed_at IS NULL")
    op.alter_column("subscriptions", "confirmed_at", existing_type=sa.DateTime(timezone=True), nullable=False)


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM subscription_payment_requests
      WHERE paid_at IS NOT NULL AND subscription_id IS NULL) THEN
      RAISE EXCEPTION 'Resolve captured payment requests before downgrading'; END IF; END $$""")
    op.alter_column("subscriptions", "confirmed_at", existing_type=sa.DateTime(timezone=True), nullable=True)
    # Pending request references may overlap newer confirmed subscription IDs, so allocate fresh IDs.
    op.execute("""INSERT INTO subscriptions (customer_id,plan_name,price_rupees,credits,starts_on,ends_on,
        payment_method,razorpay_order_id,razorpay_payment_id)
        SELECT customer_id,plan_name,price_rupees,credits,starts_on,ends_on,payment_method,razorpay_order_id,razorpay_payment_id
        FROM subscription_payment_requests WHERE subscription_id IS NULL""")
    op.drop_table("subscription_payment_requests")
