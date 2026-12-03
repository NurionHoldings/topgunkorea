import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    ArkaonEvent,
    ArkaonProposal,
    AuditEvent,
    CatalogSlot,
    Collection,
    Contract,
    DesignCandidate,
    DomesticProduct,
    ExchangeRate,
    IdentityLock,
    ImportProposal,
    Inventory,
    InventoryMovement,
    KoreaAsset,
    KoreaCollectionLink,
    LabelAsset,
    LabelUse,
    LicenseContract,
    LicenseGrant,
    Manufacturer,
    Organization,
    Placement,
    PlacementEvent,
    PriceHistory,
    Product,
    ProductCollection,
    ProductMatch,
    ProductionPlan,
    RecoveryCode,
    SalesCheck,
    SimilarityFailure,
    SlotAssignment,
    StudioNote,
    User,
    Variant,
    Warehouse,
)

ORDER = [
    Organization,
    User,
    Contract,
    Product,
    Variant,
    CatalogSlot,
    IdentityLock,
    Collection,
    ProductCollection,
    PriceHistory,
    ExchangeRate,
    Warehouse,
    Inventory,
    InventoryMovement,
    RecoveryCode,
    LicenseContract,
    LicenseGrant,
    DesignCandidate,
    Manufacturer,
    ProductionPlan,
    LabelAsset,
    LabelUse,
    SalesCheck,
    ArkaonEvent,
    ArkaonProposal,
    SimilarityFailure,
    DomesticProduct,
    ProductMatch,
    SlotAssignment,
    ImportProposal,
    KoreaAsset,
    KoreaCollectionLink,
    Placement,
    PlacementEvent,
    StudioNote,
    AuditEvent,
]


def _value(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def _load(column, value):
    if value is None or not isinstance(value, str):
        return value
    name = column.type.__class__.__name__
    if name == "DateTime":
        return datetime.fromisoformat(value)
    if name == "Date":
        return date.fromisoformat(value)
    if name == "Numeric":
        return Decimal(value)
    return value


def export_backup(db: Session) -> dict:
    tables = {}
    for model in ORDER:
        rows = []
        for item in db.query(model).all():
            rows.append({column.key: _value(getattr(item, column.key)) for column in model.__table__.columns})
        tables[model.__tablename__] = rows
    return {"format": "topgunkorea-backup-1", "environment": get_settings().app_env, "tables": tables}


def restore_backup(db: Session, payload: dict, *, confirm: bool = False) -> dict:
    if payload.get("format") != "topgunkorea-backup-1":
        raise RuntimeError("백업 형식이 아닙니다.")
    if get_settings().app_env == "production" and not confirm:
        raise RuntimeError("운영 데이터베이스 복구는 확인 값이 필요합니다.")
    inserted = 0
    for model in ORDER:
        columns = {column.key: column for column in model.__table__.columns}
        pending = False
        for item in payload["tables"].get(model.__tablename__, []):
            if db.get(model, item["id"]) is not None:
                continue
            values = {key: _load(columns[key], value) for key, value in item.items() if key in columns}
            db.add(model(**values))
            inserted += 1
            pending = True
        if pending:
            db.flush()
    db.commit()
    return {"inserted": inserted}


def main():
    import sys

    from app.db import make_engine, make_session_factory

    if len(sys.argv) != 3 or sys.argv[1] not in {"export", "restore"}:
        raise SystemExit("사용법: python -m app.backup export|restore 파일.json")
    engine = make_engine()
    db = make_session_factory(engine)()
    path = Path(sys.argv[2])
    try:
        if sys.argv[1] == "export":
            path.write_text(json.dumps(export_backup(db), ensure_ascii=False), encoding="utf-8")
        else:
            restore_backup(db, json.loads(path.read_text(encoding="utf-8")))
    finally:
        db.close()


if __name__ == "__main__":
    main()
