from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def timestamps():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)


def upgrade():
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("legal_name", sa.String(200), nullable=False),
        sa.Column("business_number", sa.String(40)),
        sa.Column("contact_name", sa.String(100)),
        sa.Column("contact_phone", sa.String(40)),
        sa.Column("region", sa.String(100)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("fee_policy", sa.Text()),
        timestamps(),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("email", sa.String(200), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(200), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id")),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("totp_secret", sa.String(80)),
        sa.Column("failed_attempts", sa.Integer(), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        timestamps(),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        timestamps(),
    )
    op.create_table(
        "contracts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("terms", sa.Text()),
        timestamps(),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("handle", sa.String(300), nullable=False, unique=True),
        sa.Column("us_product_id", sa.BigInteger()),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("product_type", sa.String(200)),
        sa.Column("source_url", sa.Text()),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("us_price", sa.Numeric(12, 2)),
        sa.Column("us_compare_at", sa.Numeric(12, 2)),
        sa.Column("on_sale", sa.Boolean(), nullable=False),
        sa.Column("us_availability", sa.String(32), nullable=False),
        sa.Column("checked_at", sa.String(40)),
        sa.Column("image_status", sa.String(32), nullable=False),
        sa.Column("images", postgresql.JSONB(), nullable=False),
        sa.Column("options", postgresql.JSONB(), nullable=False),
        sa.Column("domestic_sale_status", sa.String(32), nullable=False),
        sa.Column("domestic_stock_status", sa.String(32), nullable=False),
    )
    op.create_table(
        "variants",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("us_variant_id", sa.BigInteger()),
        sa.Column("sku", sa.String(120)),
        sa.Column("title", sa.String(300)),
        sa.Column("option1", sa.String(120)),
        sa.Column("option2", sa.String(120)),
        sa.Column("option3", sa.String(120)),
        sa.Column("us_price", sa.Numeric(12, 2)),
        sa.Column("us_compare_at", sa.Numeric(12, 2)),
        sa.Column("available", sa.Boolean()),
    )
    op.create_table(
        "collections",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("handle", sa.String(200), nullable=False, unique=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("product_count", sa.Integer(), nullable=False),
    )
    op.create_table(
        "product_collections",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("collection_id", sa.String(32), sa.ForeignKey("collections.id"), nullable=False),
        sa.UniqueConstraint("product_id", "collection_id"),
    )
    op.create_table(
        "price_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("us_price", sa.Numeric(12, 2)),
        sa.Column("us_compare_at", sa.Numeric(12, 2)),
        sa.Column("source", sa.String(80), nullable=False),
        sa.Column("checked_at", sa.String(40)),
        timestamps(),
    )
    op.create_table(
        "exchange_rates",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("usd_krw", sa.Numeric(12, 2), nullable=False),
        sa.Column("as_of", sa.String(20), nullable=False),
        sa.Column("source", sa.String(120), nullable=False),
        sa.Column("publisher", sa.String(200)),
        sa.Column("note", sa.Text()),
        sa.Column("applied", sa.Boolean(), nullable=False),
        timestamps(),
        sa.Column("actor_id", sa.String(32)),
    )
    op.create_table(
        "warehouses",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id")),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        timestamps(),
    )
    op.create_table(
        "inventory",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("warehouse_id", sa.String(32), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("quantity", sa.Integer()),
        sa.Column("status", sa.String(32), nullable=False),
        sa.UniqueConstraint("warehouse_id", "product_id"),
    )
    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("inventory_id", sa.String(32), sa.ForeignKey("inventory.id")),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("quantity_before", sa.Integer()),
        sa.Column("quantity_after", sa.Integer()),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("result", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(32)),
        timestamps(),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.String(32)),
        sa.Column("actor_role", sa.String(32)),
        sa.Column("organization_id", sa.String(32)),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("result", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("before", postgresql.JSONB()),
        sa.Column("after", postgresql.JSONB()),
    )


def downgrade():
    for name in ["audit_events", "inventory_movements", "inventory", "warehouses", "exchange_rates", "price_history", "product_collections", "collections", "variants", "products", "contracts", "sessions", "users", "organizations"]:
        op.drop_table(name)
