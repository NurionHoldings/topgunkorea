import uuid
from datetime import date, datetime, timezone

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def now():
    return datetime.now(timezone.utc)


def new_id():
    return uuid.uuid4().hex


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32), index=True)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    totp_secret: Mapped[str | None] = mapped_column(String(80), nullable=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_required: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purpose: Mapped[str] = mapped_column(String(16), default="full")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    legal_name: Mapped[str] = mapped_column(String(200))
    business_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    region: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="submitted", index=True)
    data_class: Mapped[str] = mapped_column(String(32), default="trial")
    fee_policy: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Contract(Base):
    __tablename__ = "contracts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="unspecified")
    terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    handle: Mapped[str] = mapped_column(String(300), unique=True, index=True)
    us_product_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    title: Mapped[str] = mapped_column(Text)
    product_type: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    us_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    us_compare_at: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    on_sale: Mapped[bool] = mapped_column(Boolean, default=False)
    us_availability: Mapped[str] = mapped_column(String(32), default="unknown")
    checked_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    image_status: Mapped[str] = mapped_column(String(32), default="unavailable")
    images: Mapped[list] = mapped_column(JSONB, default=list)
    options: Mapped[list] = mapped_column(JSONB, default=list)
    domestic_sale_status: Mapped[str] = mapped_column(String(32), default="pending")
    domestic_stock_status: Mapped[str] = mapped_column(String(32), default="unknown")
    supply_path: Mapped[str] = mapped_column(String(32), default="unspecified")
    variants: Mapped[list["Variant"]] = relationship(back_populates="product")


class Variant(Base):
    __tablename__ = "variants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    us_variant_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sku: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    option1: Mapped[str | None] = mapped_column(String(120), nullable=True)
    option2: Mapped[str | None] = mapped_column(String(120), nullable=True)
    option3: Mapped[str | None] = mapped_column(String(120), nullable=True)
    us_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    us_compare_at: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    available: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    product: Mapped[Product] = relationship(back_populates="variants")


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    handle: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    product_count: Mapped[int] = mapped_column(Integer, default=0)


class ProductCollection(Base):
    __tablename__ = "product_collections"
    __table_args__ = (UniqueConstraint("product_id", "collection_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    collection_id: Mapped[str] = mapped_column(ForeignKey("collections.id"), index=True)


class PriceHistory(Base):
    __tablename__ = "price_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    us_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    us_compare_at: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    source: Mapped[str] = mapped_column(String(80), default="topgunstore")
    checked_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    usd_krw: Mapped[float] = mapped_column(Numeric(12, 2))
    as_of: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(120))
    publisher: Mapped[str | None] = mapped_column(String(200), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    actor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (UniqueConstraint("warehouse_id", "product_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    warehouse_id: Mapped[str] = mapped_column(ForeignKey("warehouses.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown")
    version: Mapped[int] = mapped_column(Integer, default=0)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    inventory_id: Mapped[str | None] = mapped_column(ForeignKey("inventory.id"), nullable=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    quantity_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantity_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    result: Mapped[str] = mapped_column(String(32))
    actor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RecoveryCode(Base):
    __tablename__ = "recovery_codes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    actor_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    organization_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(120))
    result: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text)
    before: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class LicenseContract(Base):
    __tablename__ = "license_contracts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(32), default="unspecified", index=True)
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    approver_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    evidence_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class LicenseGrant(Base):
    __tablename__ = "license_grants"
    __table_args__ = (UniqueConstraint("contract_id", "capability"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    contract_id: Mapped[str] = mapped_column(ForeignKey("license_contracts.id"), index=True)
    capability: Mapped[str] = mapped_column(String(32))
    scope: Mapped[str | None] = mapped_column(String(200), nullable=True)
    state: Mapped[str] = mapped_column(String(32), default="unconfirmed", index=True)
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    approver_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    evidence_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)


class DesignCandidate(Base):
    __tablename__ = "design_candidates"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Manufacturer(Base):
    __tablename__ = "manufacturers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    legal_name: Mapped[str] = mapped_column(String(200))
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="submitted")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ProductionPlan(Base):
    __tablename__ = "production_plans"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    design_candidate_id: Mapped[str | None] = mapped_column(ForeignKey("design_candidates.id"), nullable=True)
    product_id: Mapped[str | None] = mapped_column(ForeignKey("products.id"), nullable=True, index=True)
    supply_path: Mapped[str] = mapped_column(String(32), index=True)
    manufacturer_id: Mapped[str | None] = mapped_column(ForeignKey("manufacturers.id"), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    fabric: Mapped[str | None] = mapped_column(String(200), nullable=True)
    trims: Mapped[str | None] = mapped_column(String(200), nullable=True)
    manufacturing_cost: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    planned_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stage: Mapped[str] = mapped_column(String(32), default="idea")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LabelAsset(Base):
    __tablename__ = "label_assets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(32))
    version: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(32), default="unapproved")
    artwork_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LabelUse(Base):
    __tablename__ = "label_uses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    asset_id: Mapped[str] = mapped_column(ForeignKey("label_assets.id"), index=True)
    product_id: Mapped[str | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    spec: Mapped[str | None] = mapped_column(String(200), nullable=True)
    position: Mapped[str | None] = mapped_column(String(200), nullable=True)
    origin_country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    quality_mark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="not_applied")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SalesCheck(Base):
    __tablename__ = "sales_checks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    color: Mapped[str | None] = mapped_column(String(120), nullable=True)
    size: Mapped[str | None] = mapped_column(String(120), nullable=True)
    explicit_choice: Mapped[bool] = mapped_column(Boolean, default=False)
    domestic_stock_status: Mapped[str] = mapped_column(String(32))
    us_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    domestic_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    result: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ArkaonEvent(Base):
    __tablename__ = "arkaon_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    source_handle: Mapped[str | None] = mapped_column(String(300), nullable=True)
    target_handle: Mapped[str | None] = mapped_column(String(300), nullable=True)
    similarity: Mapped[float | None] = mapped_column(Numeric(6, 4), nullable=True)
    result: Mapped[str] = mapped_column(String(32), default="recorded")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ArkaonProposal(Base):
    __tablename__ = "arkaon_proposals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    summary: Mapped[str] = mapped_column(Text)
    changes_price: Mapped[bool] = mapped_column(Boolean, default=False)
    changes_stock: Mapped[bool] = mapped_column(Boolean, default=False)
    changes_payment: Mapped[bool] = mapped_column(Boolean, default=False)
    changes_license: Mapped[bool] = mapped_column(Boolean, default=False)
    operator_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SimilarityFailure(Base):
    __tablename__ = "similarity_failures"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    source_handle: Mapped[str] = mapped_column(String(300))
    candidate_handle: Mapped[str] = mapped_column(String(300))
    similarity: Mapped[float | None] = mapped_column(Numeric(6, 4), nullable=True)
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class DomesticProduct(Base):
    __tablename__ = "domestic_products"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    supply_path: Mapped[str] = mapped_column(String(32))
    us_price: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    images: Mapped[list] = mapped_column(JSONB, default=list)
    source_handle: Mapped[str | None] = mapped_column(String(300), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    material: Mapped[str | None] = mapped_column(String(200), nullable=True)
    quality_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sale_price_krw: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    sku: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)
    color: Mapped[str | None] = mapped_column(String(80), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    studio_status: Mapped[str] = mapped_column(String(32), default="draft")
    registration_mode: Mapped[str | None] = mapped_column(String(8), nullable=True)
    paired_product_id: Mapped[str | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ProductMatch(Base):
    __tablename__ = "product_matches"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    us_product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    domestic_product_id: Mapped[str] = mapped_column(ForeignKey("domestic_products.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="proposed")
    basis: Mapped[str] = mapped_column(String(32), default="operator")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ImportProposal(Base):
    __tablename__ = "import_proposals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(32))
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="proposal")
    executed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KoreaAsset(Base):
    __tablename__ = "korea_assets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    domestic_product_id: Mapped[str | None] = mapped_column(ForeignKey("domestic_products.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(32), default="original")
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(300))
    byte_size: Mapped[int] = mapped_column(Integer)
    optimized: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KoreaCollectionLink(Base):
    __tablename__ = "korea_collection_links"
    __table_args__ = (UniqueConstraint("domestic_product_id", "collection_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    domestic_product_id: Mapped[str] = mapped_column(ForeignKey("domestic_products.id"), index=True)
    collection_id: Mapped[str] = mapped_column(ForeignKey("collections.id"), index=True)
    confidence: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text)


class Placement(Base):
    __tablename__ = "placements"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    us_product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    domestic_product_id: Mapped[str | None] = mapped_column(ForeignKey("domestic_products.id"), nullable=True)
    mode: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="draft")
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PlacementEvent(Base):
    __tablename__ = "placement_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    placement_id: Mapped[str] = mapped_column(ForeignKey("placements.id"), index=True)
    action: Mapped[str] = mapped_column(String(32))
    mode: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CatalogSlot(Base):
    __tablename__ = "catalog_slots"

    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    area: Mapped[str] = mapped_column(String(32))
    ref_handle: Mapped[str] = mapped_column(String(300))


class SlotAssignment(Base):
    __tablename__ = "slot_assignments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    slot_id: Mapped[str] = mapped_column(ForeignKey("catalog_slots.id"), index=True)
    domestic_product_id: Mapped[str | None] = mapped_column(ForeignKey("domestic_products.id"), nullable=True)
    mode: Mapped[str] = mapped_column(String(32))
    visibility: Mapped[str] = mapped_column(String(16), default="private")
    status: Mapped[str] = mapped_column(String(32), default="test_draft")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class IdentityLock(Base):
    __tablename__ = "identity_locks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    handle: Mapped[str] = mapped_column(String(300))
    title: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class WorkRecord(Base):
    __tablename__ = "work_records"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    subject: Mapped[str] = mapped_column(String(300), index=True)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    actual: Mapped[bool] = mapped_column(Boolean, default=False)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StudioNote(Base):
    __tablename__ = "studio_notes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    domestic_product_id: Mapped[str] = mapped_column(ForeignKey("domestic_products.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    note: Mapped[str] = mapped_column(Text)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
