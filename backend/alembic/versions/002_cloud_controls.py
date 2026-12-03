from alembic import op
import sqlalchemy as sa

revision = "002_cloud_controls"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("mfa_required", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("mfa_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("sessions", sa.Column("purpose", sa.String(16), nullable=False, server_default="full"))
    op.add_column("organizations", sa.Column("data_class", sa.String(32), nullable=False, server_default="trial"))
    op.add_column("inventory", sa.Column("version", sa.Integer(), nullable=False, server_default="0"))
    op.create_table(
        "recovery_codes",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute(
        """
        CREATE FUNCTION forbid_audit_mutation() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'audit events are append-only';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_events_no_mutation
        BEFORE UPDATE OR DELETE ON audit_events
        FOR EACH ROW EXECUTE FUNCTION forbid_audit_mutation()
        """
    )


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS audit_events_no_mutation ON audit_events")
    op.execute("DROP FUNCTION IF EXISTS forbid_audit_mutation()")
    op.drop_table("recovery_codes")
    op.drop_column("inventory", "version")
    op.drop_column("organizations", "data_class")
    op.drop_column("sessions", "purpose")
    op.drop_column("users", "mfa_confirmed")
    op.drop_column("users", "mfa_required")
    op.drop_column("users", "must_change_password")
