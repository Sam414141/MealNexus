"""Split daily publications while preserving legacy regular-order choices."""

from alembic import op
import sqlalchemy as sa

revision = "0017_separate_menu_types"
down_revision = "0016_order_refund_reviews"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("daily_menus", sa.Column("menu_type", sa.String(16), nullable=False, server_default="regular"))
    op.drop_constraint("daily_menus_service_date_key", "daily_menus", type_="unique")
    op.create_unique_constraint("uq_daily_menu_date_type", "daily_menus", ["service_date", "menu_type"])
    op.create_check_constraint("ck_daily_menu_type", "daily_menus", "menu_type IN ('regular', 'subscription')")
    op.execute("""
        INSERT INTO daily_menus (service_date, published_at, published_by, menu_type)
        SELECT day.service_date, day.published_at, day.published_by, 'subscription'
        FROM daily_menus AS day
        WHERE EXISTS (
            SELECT 1 FROM daily_menu_items AS item WHERE item.menu_id = day.id AND item.subscription_lunch
        )
    """)
    op.execute("""
        INSERT INTO daily_menu_items
            (menu_id, food_item_id, name, description, category, price_rupees, subscription_lunch, available, photo_id)
        SELECT included.id, item.food_item_id, item.name, item.description, item.category,
            item.price_rupees, TRUE, item.available, item.photo_id
        FROM daily_menu_items AS item
        JOIN daily_menus AS regular ON regular.id = item.menu_id AND regular.menu_type = 'regular'
        JOIN daily_menus AS included ON included.service_date = regular.service_date
            AND included.menu_type = 'subscription'
        WHERE item.subscription_lunch
        ORDER BY item.id
    """)


def downgrade():
    # The old schema has one snapshot per dish/date, so retain regular pricing for shared dishes.
    op.execute("""
        INSERT INTO daily_menus (service_date, published_at, published_by, menu_type)
        SELECT service_date, published_at, published_by, 'regular' FROM daily_menus
        WHERE menu_type = 'subscription'
        ON CONFLICT (service_date, menu_type) DO NOTHING
    """)
    op.execute("UPDATE daily_menu_items SET subscription_lunch = FALSE")
    op.execute("""
        INSERT INTO daily_menu_items
            (menu_id, food_item_id, name, description, category, price_rupees, subscription_lunch, available, photo_id)
        SELECT regular.id, item.food_item_id, item.name, item.description, item.category,
            item.price_rupees, TRUE, item.available, item.photo_id
        FROM daily_menu_items AS item
        JOIN daily_menus AS included ON included.id = item.menu_id AND included.menu_type = 'subscription'
        JOIN daily_menus AS regular ON regular.service_date = included.service_date AND regular.menu_type = 'regular'
        ON CONFLICT (menu_id, food_item_id) DO UPDATE SET subscription_lunch = TRUE
    """)
    op.execute("DELETE FROM daily_menu_items WHERE menu_id IN (SELECT id FROM daily_menus WHERE menu_type = 'subscription')")
    op.execute("DELETE FROM daily_menus WHERE menu_type = 'subscription'")
    op.drop_constraint("ck_daily_menu_type", "daily_menus", type_="check")
    op.drop_constraint("uq_daily_menu_date_type", "daily_menus", type_="unique")
    op.create_unique_constraint("daily_menus_service_date_key", "daily_menus", ["service_date"])
    op.drop_column("daily_menus", "menu_type")
