from alembic import op
import sqlalchemy as sa

revision = "006_licensed_matching"
down_revision = "005_domestic_products"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("domestic_products", sa.Column("country", sa.String(80)))
    op.add_column("domestic_products", sa.Column("material", sa.String(200)))
    op.add_column("domestic_products", sa.Column("quality_note", sa.Text()))
    op.add_column("domestic_products", sa.Column("lead_time_days", sa.Integer()))
    op.add_column("domestic_products", sa.Column("sale_price_krw", sa.Numeric(12, 2)))
    op.create_table(
        "product_matches",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("us_product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("domestic_product_id", sa.String(32), sa.ForeignKey("domestic_products.id"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="proposed"),
        sa.Column("basis", sa.String(32), nullable=False, server_default="operator"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_product_matches_us_product_id", "product_matches", ["us_product_id"])
    op.create_table(
        "import_proposals",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("quantity", sa.Integer()),
        sa.Column("status", sa.String(32), nullable=False, server_default="proposal"),
        sa.Column("executed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "korea_assets",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("domestic_product_id", sa.String(32), sa.ForeignKey("domestic_products.id")),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_key", sa.String(300), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("optimized", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_korea_assets_sha256", "korea_assets", ["sha256"])
    op.create_table(
        "korea_collection_links",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("domestic_product_id", sa.String(32), sa.ForeignKey("domestic_products.id"), nullable=False),
        sa.Column("collection_id", sa.String(32), sa.ForeignKey("collections.id"), nullable=False),
        sa.Column("confidence", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.UniqueConstraint("domestic_product_id", "collection_id"),
    )
    op.create_table(
        "placements",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("us_product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("domestic_product_id", sa.String(32), sa.ForeignKey("domestic_products.id")),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("applied", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "placement_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("placement_id", sa.String(32), sa.ForeignKey("placements.id"), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("placement_events")
    op.drop_table("placements")
    op.drop_table("korea_collection_links")
    op.drop_index("ix_korea_assets_sha256", table_name="korea_assets")
    op.drop_table("korea_assets")
    op.drop_table("import_proposals")
    op.drop_index("ix_product_matches_us_product_id", table_name="product_matches")
    op.drop_table("product_matches")
    op.drop_column("domestic_products", "sale_price_krw")
    op.drop_column("domestic_products", "lead_time_days")
    op.drop_column("domestic_products", "quality_note")
    op.drop_column("domestic_products", "material")
    op.drop_column("domestic_products", "country")
