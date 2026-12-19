"""Staff role, assigned meal modes, kitchen tasks and attendance."""
from alembic import op
import sqlalchemy as sa

revision = "0007_staff_operations"
down_revision = "0006_menu_orders"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("customers", sa.Column("is_staff", sa.Boolean(), nullable=False, server_default="false"))
    op.create_check_constraint("ck_account_single_privileged_role", "customers", "NOT (is_admin AND is_staff)")
    op.add_column("meal_bookings", sa.Column("service_mode", sa.String(16), nullable=False, server_default="dine_in"))
    op.add_column("meal_bookings", sa.Column("delivery_address", sa.String(350)))
    op.create_check_constraint("ck_meal_service_mode", "meal_bookings", "service_mode IN ('dine_in', 'takeaway', 'tiffin')")
    op.create_check_constraint("ck_meal_delivery_address", "meal_bookings",
                               "(service_mode = 'tiffin' AND delivery_address IS NOT NULL AND length(delivery_address) > 0) OR "
                               "(service_mode <> 'tiffin' AND delivery_address IS NULL)")
    op.create_table("kitchen_tasks",
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("booking_id", sa.Integer, sa.ForeignKey("meal_bookings.id")),
                    sa.Column("order_id", sa.Integer, sa.ForeignKey("regular_orders.id")),
                    sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
                    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("updated_by", sa.Integer, sa.ForeignKey("customers.id"), nullable=False),
                    sa.Column("pickup_code", sa.String(32)),
                    sa.Column("handover_status", sa.String(16)),
                    sa.Column("handover_at", sa.DateTime(timezone=True)),
                    sa.Column("handover_by", sa.Integer, sa.ForeignKey("customers.id")),
                    sa.Column("dispatched_at", sa.DateTime(timezone=True)),
                    sa.Column("dispatched_by", sa.Integer, sa.ForeignKey("customers.id")),
                    sa.Column("problem_reason", sa.String(300)),
                    sa.CheckConstraint("(booking_id IS NULL) <> (order_id IS NULL)", name="ck_kitchen_task_source"),
                    sa.CheckConstraint("status IN ('pending','preparing','ready','completed')", name="ck_kitchen_task_status"),
                    sa.CheckConstraint("handover_status IS NULL OR handover_status IN ('picked_up','dispatched','delivered','problem')",
                                       name="ck_kitchen_handover_status"),
                    sa.UniqueConstraint("booking_id", name="uq_kitchen_booking"),
                    sa.UniqueConstraint("order_id", name="uq_kitchen_order"),
                    sa.UniqueConstraint("pickup_code", name="uq_kitchen_pickup"))
    op.create_table("meal_attendance",
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("booking_id", sa.Integer, sa.ForeignKey("meal_bookings.id"), nullable=False, unique=True),
                    sa.Column("staff_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False),
                    sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("meal_attendance")
    op.drop_table("kitchen_tasks")
    op.drop_constraint("ck_meal_delivery_address", "meal_bookings", type_="check")
    op.drop_constraint("ck_meal_service_mode", "meal_bookings", type_="check")
    op.drop_column("meal_bookings", "delivery_address")
    op.drop_column("meal_bookings", "service_mode")
    op.drop_constraint("ck_account_single_privileged_role", "customers", type_="check")
    op.drop_column("customers", "is_staff")
