"""Admin catalog, account status, stock ledger and provisional service schedule."""
from alembic import op
import sqlalchemy as sa

revision = "0008_admin_controls"
down_revision = "0007_staff_operations"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("customers", sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"))
    plans = op.create_table(
        "meal_plans",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("price_rupees", sa.Integer, nullable=False),
        sa.Column("credits", sa.Integer, nullable=False),
        sa.Column("days", sa.Integer, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.CheckConstraint("price_rupees > 0 AND credits > 0 AND days >= credits", name="ck_meal_plan_terms"),
    )
    op.bulk_insert(plans, [
        {"key": "starter", "name": "Starter Lunch Plan", "price_rupees": 1350, "credits": 15, "days": 20},
        {"key": "standard", "name": "Standard Lunch Plan", "price_rupees": 2400, "credits": 30, "days": 40},
        {"key": "extended", "name": "Extended Lunch Plan", "price_rupees": 3375, "credits": 45, "days": 60},
    ])
    op.create_table(
        "inventory_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 3), nullable=False),
        sa.Column("reorder_level", sa.Numeric(12, 3), nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity >= 0 AND reorder_level >= 0", name="ck_inventory_quantities"),
    )
    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("item_id", sa.Integer, sa.ForeignKey("inventory_items.id"), nullable=False),
        sa.Column("admin_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("delta", sa.Numeric(12, 3), nullable=False),
        sa.Column("resulting_quantity", sa.Numeric(12, 3), nullable=False),
        sa.Column("reorder_level", sa.Numeric(12, 3), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_inventory_movements_item_id", "inventory_movements", ["item_id"])
    proposal = op.create_table(
        "timing_proposals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("starts_at", sa.String(5)),
        sa.Column("ends_at", sa.String(5)),
        sa.Column("updated_by", sa.Integer, sa.ForeignKey("customers.id")),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("id = 1", name="ck_single_timing_proposal"),
    )
    op.bulk_insert(proposal, [{"id": 1}])


def downgrade():
    op.drop_table("timing_proposals")
    op.drop_table("inventory_movements")
    op.drop_table("inventory_items")
    op.drop_table("meal_plans")
    op.drop_column("customers", "is_active")
