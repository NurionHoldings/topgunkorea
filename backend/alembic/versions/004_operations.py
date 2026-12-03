from alembic import op
import sqlalchemy as sa

revision = "004_operations"
down_revision = "003_supply_path"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "license_contracts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="unspecified"),
        sa.Column("starts_on", sa.Date()),
        sa.Column("ends_on", sa.Date()),
        sa.Column("approver_name", sa.String(100)),
        sa.Column("evidence_ref", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_license_contracts_status", "license_contracts", ["status"])
    op.create_table(
        "license_grants",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("contract_id", sa.String(32), sa.ForeignKey("license_contracts.id"), nullable=False),
        sa.Column("capability", sa.String(32), nullable=False),
        sa.Column("scope", sa.String(200)),
        sa.Column("state", sa.String(32), nullable=False, server_default="unconfirmed"),
        sa.Column("starts_on", sa.Date()),
        sa.Column("ends_on", sa.Date()),
        sa.Column("approver_name", sa.String(100)),
        sa.Column("evidence_ref", sa.String(300)),
        sa.UniqueConstraint("contract_id", "capability"),
    )
    op.create_index("ix_license_grants_contract_id", "license_grants", ["contract_id"])
    op.create_index("ix_license_grants_state", "license_grants", ["state"])
    op.create_table(
        "design_candidates",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "manufacturers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("legal_name", sa.String(200), nullable=False),
        sa.Column("country", sa.String(80)),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "production_plans",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("design_candidate_id", sa.String(32), sa.ForeignKey("design_candidates.id")),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id")),
        sa.Column("supply_path", sa.String(32), nullable=False),
        sa.Column("manufacturer_id", sa.String(32), sa.ForeignKey("manufacturers.id")),
        sa.Column("country", sa.String(80)),
        sa.Column("fabric", sa.String(200)),
        sa.Column("trims", sa.String(200)),
        sa.Column("manufacturing_cost", sa.Numeric(12, 2)),
        sa.Column("planned_quantity", sa.Integer()),
        sa.Column("stage", sa.String(32), nullable=False, server_default="idea"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_production_plans_supply_path", "production_plans", ["supply_path"])
    op.create_table(
        "label_assets",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("version", sa.String(80), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="unapproved"),
        sa.Column("artwork_ref", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "label_uses",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("asset_id", sa.String(32), sa.ForeignKey("label_assets.id"), nullable=False),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id")),
        sa.Column("spec", sa.String(200)),
        sa.Column("position", sa.String(200)),
        sa.Column("origin_country", sa.String(80)),
        sa.Column("quality_mark", sa.String(200)),
        sa.Column("status", sa.String(32), nullable=False, server_default="not_applied"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "sales_checks",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("product_id", sa.String(32), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("color", sa.String(120)),
        sa.Column("size", sa.String(120)),
        sa.Column("explicit_choice", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("domestic_stock_status", sa.String(32), nullable=False),
        sa.Column("us_price", sa.Numeric(12, 2)),
        sa.Column("domestic_price", sa.Numeric(12, 2)),
        sa.Column("result", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "arkaon_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("source_handle", sa.String(300)),
        sa.Column("target_handle", sa.String(300)),
        sa.Column("similarity", sa.Numeric(6, 4)),
        sa.Column("result", sa.String(32), nullable=False, server_default="recorded"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_arkaon_events_kind", "arkaon_events", ["kind"])
    op.create_table(
        "arkaon_proposals",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("changes_price", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("changes_stock", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("changes_payment", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("changes_license", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("operator_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("applied", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "similarity_failures",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("source_handle", sa.String(300), nullable=False),
        sa.Column("candidate_handle", sa.String(300), nullable=False),
        sa.Column("similarity", sa.Numeric(6, 4)),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("similarity_failures")
    op.drop_table("arkaon_proposals")
    op.drop_index("ix_arkaon_events_kind", table_name="arkaon_events")
    op.drop_table("arkaon_events")
    op.drop_table("sales_checks")
    op.drop_table("label_uses")
    op.drop_table("label_assets")
    op.drop_index("ix_production_plans_supply_path", table_name="production_plans")
    op.drop_table("production_plans")
    op.drop_table("manufacturers")
    op.drop_table("design_candidates")
    op.drop_index("ix_license_grants_state", table_name="license_grants")
    op.drop_index("ix_license_grants_contract_id", table_name="license_grants")
    op.drop_table("license_grants")
    op.drop_index("ix_license_contracts_status", table_name="license_contracts")
    op.drop_table("license_contracts")
