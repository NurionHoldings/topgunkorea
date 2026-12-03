from alembic import op
import sqlalchemy as sa

revision = "007_product_studio"
down_revision = "006_licensed_matching"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("domestic_products", sa.Column("sku", sa.String(40)))
    op.add_column("domestic_products", sa.Column("color", sa.String(80)))
    op.add_column("domestic_products", sa.Column("description", sa.Text()))
    op.add_column("domestic_products", sa.Column("studio_status", sa.String(32), nullable=False, server_default="draft"))
    op.create_index("ix_domestic_products_sku", "domestic_products", ["sku"], unique=True)
    op.add_column("korea_assets", sa.Column("kind", sa.String(32), nullable=False, server_default="original"))
    op.create_table(
        "studio_notes",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("domestic_product_id", sa.String(32), sa.ForeignKey("domestic_products.id"), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("applied", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("studio_notes")
    op.drop_column("korea_assets", "kind")
    op.drop_index("ix_domestic_products_sku", table_name="domestic_products")
    op.drop_column("domestic_products", "studio_status")
    op.drop_column("domestic_products", "description")
    op.drop_column("domestic_products", "color")
    op.drop_column("domestic_products", "sku")
