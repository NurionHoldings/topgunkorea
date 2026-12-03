from alembic import op
import sqlalchemy as sa

revision = "008_private_slots"
down_revision = "007_product_studio"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("domestic_products", sa.Column("registration_mode", sa.String(8)))
    op.add_column("domestic_products", sa.Column("paired_product_id", sa.String(32), sa.ForeignKey("products.id")))
    op.create_table(
        "catalog_slots",
        sa.Column("id", sa.String(160), primary_key=True),
        sa.Column("area", sa.String(32), nullable=False),
        sa.Column("ref_handle", sa.String(300), nullable=False),
    )
    op.create_table(
        "slot_assignments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("slot_id", sa.String(160), sa.ForeignKey("catalog_slots.id"), nullable=False),
        sa.Column("domestic_product_id", sa.String(32), sa.ForeignKey("domestic_products.id")),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("visibility", sa.String(16), nullable=False, server_default="private"),
        sa.Column("status", sa.String(32), nullable=False, server_default="test_draft"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "identity_locks",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("handle", sa.String(300), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("identity_locks")
    op.drop_table("slot_assignments")
    op.drop_table("catalog_slots")
    op.drop_column("domestic_products", "paired_product_id")
    op.drop_column("domestic_products", "registration_mode")
