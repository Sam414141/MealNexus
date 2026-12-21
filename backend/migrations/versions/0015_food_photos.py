"""Store optional food photos and snapshot their references when publishing menus."""
from alembic import op
import sqlalchemy as sa

revision = "0015_food_photos"
down_revision = "0014_service_preferences"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "food_photos",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )
    for table in ("food_items", "daily_menu_items"):
        op.add_column(table, sa.Column("photo_id", sa.String(32), nullable=True))
        op.create_foreign_key(f"fk_{table}_photo", table, "food_photos", ["photo_id"], ["id"])


def downgrade():
    for table in ("daily_menu_items", "food_items"):
        op.drop_constraint(f"fk_{table}_photo", table, type_="foreignkey")
        op.drop_column(table, "photo_id")
    op.drop_table("food_photos")
