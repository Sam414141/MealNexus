"""Daily published menus and separately paid regular orders."""
from alembic import op
import sqlalchemy as sa

revision = "0006_menu_orders"
down_revision = "0005_meal_calendar"
branch_labels = None
depends_on = None


def food_columns():
    return (
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("price_rupees", sa.Integer, nullable=False),
        sa.Column("subscription_lunch", sa.Boolean, nullable=False),
    )


def upgrade():
    op.create_table("food_items",
                    sa.Column("id", sa.Integer, primary_key=True),
                    *food_columns(), sa.UniqueConstraint("name"))
    op.create_table("daily_menus",
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("service_date", sa.Date, nullable=False, unique=True),
                    sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("published_by", sa.Integer, sa.ForeignKey("customers.id"), nullable=False))
    op.create_table("daily_menu_items",
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("menu_id", sa.Integer, sa.ForeignKey("daily_menus.id"), nullable=False),
                    sa.Column("food_item_id", sa.Integer, sa.ForeignKey("food_items.id"), nullable=False),
                    *food_columns(), sa.Column("available", sa.Boolean, nullable=False),
                    sa.UniqueConstraint("menu_id", "food_item_id", name="uq_daily_menu_food"),
                    sa.CheckConstraint("price_rupees > 0", name="ck_daily_menu_price"))
    op.create_index("ix_daily_menu_items_menu_id", "daily_menu_items", ["menu_id"])
    op.create_table("regular_orders",
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False),
                    sa.Column("request_id", sa.String(36), nullable=False),
                    sa.Column("service_date", sa.Date, nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("fulfillment", sa.String(16), nullable=False),
                    sa.Column("instructions", sa.String(300), nullable=False),
                    sa.Column("total_rupees", sa.Integer, nullable=False),
                    sa.Column("payment_method", sa.String(16), nullable=False),
                    sa.Column("confirmed_at", sa.DateTime(timezone=True)),
                    sa.Column("confirmed_by", sa.Integer, sa.ForeignKey("customers.id")),
                    sa.Column("razorpay_order_id", sa.String(96)),
                    sa.Column("razorpay_payment_id", sa.String(96)),
                    sa.UniqueConstraint("customer_id", "request_id", name="uq_regular_order_request"),
                    sa.UniqueConstraint("razorpay_order_id", name="uq_regular_razorpay_order"),
                    sa.UniqueConstraint("razorpay_payment_id", name="uq_regular_razorpay_payment"),
                    sa.CheckConstraint("total_rupees > 0", name="ck_regular_order_total"))
    op.create_index("ix_regular_orders_customer_id", "regular_orders", ["customer_id"])
    op.create_table("regular_order_lines",
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("order_id", sa.Integer, sa.ForeignKey("regular_orders.id"), nullable=False),
                    sa.Column("food_item_id", sa.Integer, sa.ForeignKey("food_items.id"), nullable=False),
                    sa.Column("name", sa.String(100), nullable=False),
                    sa.Column("quantity", sa.Integer, nullable=False),
                    sa.Column("unit_price_rupees", sa.Integer, nullable=False),
                    sa.UniqueConstraint("order_id", "food_item_id", name="uq_regular_order_food"),
                    sa.CheckConstraint("quantity > 0 AND unit_price_rupees > 0", name="ck_regular_order_line"))
    op.create_index("ix_regular_order_lines_order_id", "regular_order_lines", ["order_id"])


def downgrade():
    op.drop_table("regular_order_lines")
    op.drop_table("regular_orders")
    op.drop_table("daily_menu_items")
    op.drop_table("daily_menus")
    op.drop_table("food_items")
