"""Subscription defaults, daily service preferences and eligible delivery PIN codes."""
from alembic import op
import sqlalchemy as sa

revision = "0014_service_preferences"
down_revision = "0013_paid_subscriptions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "delivery_pincodes",
        sa.Column("pincode", sa.String(6), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for table, stem in (("subscriptions", "subscriptions"), ("subscription_payment_requests", "subscription_requests")):
        op.add_column(table, sa.Column("default_service_mode", sa.String(16), server_default="dine_in", nullable=False))
        op.add_column(table, sa.Column("default_delivery_address", sa.String(500)))
        op.add_column(table, sa.Column("default_delivery_pincode", sa.String(6)))
        op.create_check_constraint(f"ck_{stem}_service_mode", table,
                                   "default_service_mode IN ('dine_in', 'takeaway', 'tiffin')")
        op.create_check_constraint(f"ck_{stem}_delivery", table,
            "(default_service_mode = 'tiffin' AND default_delivery_address IS NOT NULL AND default_delivery_pincode IS NOT NULL) OR "
            "(default_service_mode <> 'tiffin' AND default_delivery_address IS NULL AND default_delivery_pincode IS NULL)")
    op.alter_column("meal_bookings", "delivery_address", existing_type=sa.String(350), type_=sa.String(500))
    op.create_table(
        "meal_service_overrides",
        sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("subscriptions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("service_date", sa.Date(), primary_key=True),
        sa.Column("service_mode", sa.String(16), nullable=False),
        sa.Column("delivery_address", sa.String(500)),
        sa.CheckConstraint("service_mode IN ('dine_in', 'takeaway', 'tiffin')", name="ck_meal_override_mode"),
        sa.CheckConstraint("(service_mode = 'tiffin' AND delivery_address IS NOT NULL) OR "
                           "(service_mode <> 'tiffin' AND delivery_address IS NULL)", name="ck_meal_override_address"),
    )


def downgrade():
    # Refuse to discard active policy data or truncate any recorded address.
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM meal_service_overrides)
        OR EXISTS (SELECT 1 FROM subscriptions WHERE default_service_mode <> 'dine_in')
        OR EXISTS (SELECT 1 FROM subscription_payment_requests WHERE default_service_mode <> 'dine_in')
        OR EXISTS (SELECT 1 FROM delivery_pincodes)
        OR EXISTS (SELECT 1 FROM meal_bookings WHERE length(delivery_address) > 350)
        THEN RAISE EXCEPTION 'Back up and resolve service preferences before downgrading'; END IF; END $$""")
    op.drop_table("meal_service_overrides")
    op.alter_column("meal_bookings", "delivery_address", existing_type=sa.String(500), type_=sa.String(350))
    for table, stem in (("subscription_payment_requests", "subscription_requests"), ("subscriptions", "subscriptions")):
        op.drop_constraint(f"ck_{stem}_delivery", table, type_="check")
        op.drop_constraint(f"ck_{stem}_service_mode", table, type_="check")
        op.drop_column(table, "default_delivery_pincode")
        op.drop_column(table, "default_delivery_address")
        op.drop_column(table, "default_service_mode")
    op.drop_table("delivery_pincodes")
