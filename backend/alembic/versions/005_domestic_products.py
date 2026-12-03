from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "005_domestic_products"
down_revision = "004_operations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "domestic_products",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("supply_path", sa.String(32), nullable=False),
        sa.Column("us_price", sa.Numeric(12, 2)),
        sa.Column("images", JSONB, nullable=False, server_default="[]"),
        sa.Column("source_handle", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("domestic_products")
