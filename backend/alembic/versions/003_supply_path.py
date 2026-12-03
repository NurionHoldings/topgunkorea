from alembic import op
import sqlalchemy as sa

revision = "003_supply_path"
down_revision = "002_cloud_controls"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("products", sa.Column("supply_path", sa.String(32), nullable=False, server_default="unspecified"))


def downgrade():
    op.drop_column("products", "supply_path")
