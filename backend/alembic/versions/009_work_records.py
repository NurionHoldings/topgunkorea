from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "009_work_records"
down_revision = "008_private_slots"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "work_records",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("subject", sa.String(300), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("actual", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("applied", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_work_records_kind", "work_records", ["kind"])
    op.create_index("ix_work_records_subject", "work_records", ["subject"])


def downgrade():
    op.drop_index("ix_work_records_subject", table_name="work_records")
    op.drop_index("ix_work_records_kind", table_name="work_records")
    op.drop_table("work_records")
