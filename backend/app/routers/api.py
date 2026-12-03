from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, Collection, Contract, ExchangeRate, Inventory, InventoryMovement, Organization, Product, Session as LoginSession, User, Warehouse
from app.security import allowed, audit, get_db, hash_token, new_token, require_user, session_expiry, totp_matches, verify_password

router = APIRouter(prefix="/api")

STEPS = ["submitted", "reviewing", "approved", "active"]


class LoginIn(BaseModel):
    email: str
    password: str
    totp: str | None = None


class OrganizationIn(BaseModel):
    kind: str
    legalName: str
    contactName: str | None = None
    contactPhone: str | None = None
    region: str | None = None
    businessNumber: str | None = None


class StatusIn(BaseModel):
    status: str
    reason: str = Field(min_length=2)


class SaleIn(BaseModel):
    status: str
    reason: str = Field(min_length=2)


class RateIn(BaseModel):
    usdKrw: float
    asOf: str
    source: str
    publisher: str | None = None
    note: str | None = None
    reason: str = Field(min_length=2)
    apply: bool = False


class CountIn(BaseModel):
    productHandle: str
    quantity: int | None = None
    reason: str = Field(min_length=2)


def org_view(item: Organization) -> dict:
    return {
        "id": item.id,
        "kind": item.kind,
        "legalName": item.legal_name,
        "businessNumber": item.business_number,
        "contactName": item.contact_name,
        "region": item.region,
        "status": item.status,
        "feePolicy": item.fee_policy or "미확정",
    }


@router.get("/health")
def health():
    return {"ok": True, "payment": False}


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(User.email == body.email.strip().lower())).one_or_none()
    now = datetime.now(timezone.utc)
    if user and user.locked_until and user.locked_until > now:
        audit(db, "login", "거부", "로그인 시도 제한 중입니다.", user)
        db.commit()
        raise HTTPException(status_code=429, detail="로그인 시도 제한 중입니다.")
    if user is None or not user.active or not verify_password(body.password, user.password_hash):
        if user:
            user.failed_attempts += 1
            if user.failed_attempts >= 5:
                user.locked_until = now + timedelta(minutes=15)
            audit(db, "login", "거부", "이메일 또는 비밀번호가 올바르지 않습니다.", user)
        else:
            audit(db, "login", "거부", "이메일 또는 비밀번호가 올바르지 않습니다.")
        db.commit()
        raise HTTPException(status_code=401, detail="이메일 또는 비밀번호가 올바르지 않습니다.")
    if not totp_matches(user.totp_secret, body.totp):
        audit(db, "login", "거부", "다중인증 코드가 필요합니다.", user)
        db.commit()
        raise HTTPException(status_code=401, detail="다중인증 코드가 필요합니다.")
    user.failed_attempts = 0
    user.locked_until = None
    token = new_token()
    db.add(LoginSession(user_id=user.id, token_hash=hash_token(token), expires_at=session_expiry()))
    audit(db, "login", "허용", "로그인했습니다.", user)
    db.commit()
    return {"token": token, "role": user.role, "email": user.email, "mfa": bool(user.totp_secret)}


@router.post("/auth/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db), user: User = Depends(require_user())):
    if authorization and authorization.startswith("Bearer "):
        token_hash = hash_token(authorization.removeprefix("Bearer ").strip())
        login = db.scalars(select(LoginSession).where(LoginSession.token_hash == token_hash)).one_or_none()
        if login:
            login.revoked_at = datetime.now(timezone.utc)
    audit(db, "logout", "허용", "로그아웃했습니다.", user)
    db.commit()
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(require_user())):
    return {"email": user.email, "role": user.role, "organizationId": user.organization_id, "mfa": bool(user.totp_secret)}


@router.get("/summary")
def summary(db: Session = Depends(get_db), user: User = Depends(require_user("catalog.read"))):
    approved = db.scalar(select(func.count()).select_from(Organization).where(Organization.status.in_(["approved", "active"])))
    return {
        "products": db.scalar(select(func.count()).select_from(Product)),
        "collections": db.scalar(select(func.count()).select_from(Collection)),
        "approvedOrganizations": approved,
        "organizations": db.scalar(select(func.count()).select_from(Organization)),
        "unknownStock": db.scalar(select(func.count()).select_from(Product).where(Product.domestic_stock_status == "unknown")),
        "inventoryRows": db.scalar(select(func.count()).select_from(Inventory).where(Inventory.quantity.is_not(None))),
        "role": user.role,
    }


@router.get("/products")
def products(q: str = "", db: Session = Depends(get_db), user: User = Depends(require_user("catalog.read"))):
    rows = db.scalars(select(Product).order_by(Product.title)).all()
    needle = q.strip().lower()
    if needle:
        rows = [row for row in rows if needle in row.title.lower()]
    return [{
        "handle": row.handle,
        "title": row.title,
        "usPrice": float(row.us_price) if row.us_price is not None else None,
        "usCompareAt": float(row.us_compare_at) if row.us_compare_at is not None else None,
        "onSale": row.on_sale,
        "usAvailability": row.us_availability,
        "domesticSaleStatus": row.domestic_sale_status,
        "domesticStockStatus": row.domestic_stock_status,
        "imageStatus": row.image_status,
        "checkedAt": row.checked_at,
    } for row in rows]


@router.patch("/products/{handle}/us-price")
def reject_us_price(handle: str, db: Session = Depends(get_db), user: User = Depends(require_user("sale.approve"))):
    audit(db, "us-price", "거부", "미국 본사 가격은 변경하지 않습니다.", user, after={"handle": handle})
    db.commit()
    raise HTTPException(status_code=409, detail="미국 본사 가격은 변경하지 않습니다.")


@router.patch("/products/{handle}/domestic-sale")
def domestic_sale(handle: str, body: SaleIn, db: Session = Depends(get_db), user: User = Depends(require_user("sale.approve"))):
    if body.status not in {"pending", "approved", "withheld"}:
        raise HTTPException(status_code=422, detail="판매 상태가 올바르지 않습니다.")
    product = db.scalars(select(Product).where(Product.handle == handle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    before = product.domestic_sale_status
    product.domestic_sale_status = body.status
    audit(db, "domestic-sale", "허용", body.reason, user, before={"status": before}, after={"handle": handle, "status": body.status})
    db.commit()
    return {"handle": handle, "domesticSaleStatus": product.domestic_sale_status}


@router.get("/collections")
def collections(db: Session = Depends(get_db), user: User = Depends(require_user("catalog.read"))):
    rows = db.scalars(select(Collection).order_by(Collection.title)).all()
    return [{"handle": row.handle, "title": row.title, "productCount": row.product_count} for row in rows]


@router.get("/rates")
def rates(db: Session = Depends(get_db), user: User = Depends(require_user("rate.read"))):
    rows = db.scalars(select(ExchangeRate).order_by(ExchangeRate.created_at)).all()
    return [{
        "usdKrw": float(row.usd_krw),
        "asOf": row.as_of,
        "source": row.source,
        "publisher": row.publisher,
        "note": row.note,
        "applied": row.applied,
    } for row in rows]


@router.post("/rates")
def add_rate(body: RateIn, db: Session = Depends(get_db), user: User = Depends(require_user("rate.write"))):
    if "IMF" in body.source and "서울외국환중개" not in body.source:
        audit(db, "rate", "거부", "IMF 대표환율과 매매기준율을 한 출처로 기록할 수 없습니다.", user)
        db.commit()
        raise HTTPException(status_code=422, detail="환율 출처를 구분해서 기록해야 합니다.")
    if not body.source.strip():
        raise HTTPException(status_code=422, detail="환율 출처가 필요합니다.")
    if body.apply:
        for row in db.scalars(select(ExchangeRate).where(ExchangeRate.applied.is_(True))).all():
            row.applied = False
    db.add(ExchangeRate(
        usd_krw=body.usdKrw,
        as_of=body.asOf,
        source=body.source.strip(),
        publisher=body.publisher,
        note=body.note,
        applied=body.apply,
        actor_id=user.id,
    ))
    audit(db, "rate", "허용", body.reason, user, after={"usdKrw": body.usdKrw, "asOf": body.asOf, "source": body.source, "applied": body.apply})
    db.commit()
    return {"ok": True}


@router.get("/organizations")
def organizations(db: Session = Depends(get_db), user: User = Depends(require_user("org.read"))):
    query = select(Organization).order_by(Organization.created_at)
    if user.role != "operator" and user.role != "staff":
        if not user.organization_id:
            return []
        query = query.where(Organization.id == user.organization_id)
    return [org_view(item) for item in db.scalars(query).all()]


@router.get("/organizations/{org_id}")
def organization(org_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("org.read"))):
    item = db.get(Organization, org_id)
    if item is None or (user.role not in {"operator", "staff"} and item.id != user.organization_id):
        audit(db, "organization.read", "거부", "다른 조직의 정보에 접근할 수 없습니다.", user, organization_id=org_id)
        db.commit()
        raise HTTPException(status_code=404, detail="조직이 없습니다.")
    return org_view(item)


@router.post("/organizations")
def create_organization(body: OrganizationIn, db: Session = Depends(get_db), user: User = Depends(require_user("org.approve"))):
    if body.kind not in {"regional", "dealer", "vendor"}:
        raise HTTPException(status_code=422, detail="조직 유형이 올바르지 않습니다.")
    item = Organization(
        kind=body.kind,
        legal_name=body.legalName.strip(),
        business_number=body.businessNumber,
        contact_name=body.contactName,
        contact_phone=body.contactPhone,
        region=body.region,
        status="submitted",
        fee_policy=None,
    )
    db.add(item)
    db.flush()
    db.add(Contract(organization_id=item.id, status="unspecified", terms=None))
    audit(db, "organization.create", "허용", "신청 상태로 등록했습니다. 계약조건은 확정하지 않았습니다.", user, organization_id=item.id, after=org_view(item))
    db.commit()
    return org_view(item)


@router.post("/organizations/{org_id}/status")
def organization_status(org_id: str, body: StatusIn, db: Session = Depends(get_db), user: User = Depends(require_user("org.approve"))):
    item = db.get(Organization, org_id)
    if item is None:
        raise HTTPException(status_code=404, detail="조직이 없습니다.")
    if body.status not in STEPS and body.status != "rejected":
        raise HTTPException(status_code=422, detail="진행 상태가 올바르지 않습니다.")
    current = STEPS.index(item.status) if item.status in STEPS else -1
    target = STEPS.index(body.status) if body.status in STEPS else current
    if body.status != "rejected" and target != current + 1:
        audit(db, "organization.status", "거부", "신청, 심사, 승인, 활성화 순서를 건너뛸 수 없습니다.", user, organization_id=item.id)
        db.commit()
        raise HTTPException(status_code=409, detail="상태 순서를 건너뛸 수 없습니다.")
    before = item.status
    item.status = body.status
    audit(db, "organization.status", "허용", body.reason, user, organization_id=item.id, before={"status": before}, after={"status": body.status})
    db.commit()
    return org_view(item)


@router.delete("/organizations/{org_id}")
def delete_submitted(org_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("org.approve"))):
    item = db.get(Organization, org_id)
    if item is None:
        raise HTTPException(status_code=404, detail="조직이 없습니다.")
    if item.status != "submitted":
        audit(db, "organization.delete", "거부", "신청 상태만 삭제할 수 있습니다.", user, organization_id=item.id)
        db.commit()
        raise HTTPException(status_code=409, detail="신청 상태만 삭제할 수 있습니다.")
    audit(db, "organization.delete", "허용", "미승인 신청을 삭제했습니다.", user, organization_id=item.id, before=org_view(item))
    db.query(User).filter(User.organization_id == item.id).update({User.organization_id: None})
    db.query(Contract).filter(Contract.organization_id == item.id).delete()
    db.delete(item)
    db.commit()
    return {"ok": True}


@router.post("/inventory/counts")
def count_inventory(body: CountIn, db: Session = Depends(get_db), user: User = Depends(require_user("inventory.write"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    if user.role != "operator" and not user.organization_id:
        audit(db, "inventory", "거부", "소속 조직이 없어 재고를 기록할 수 없습니다.", user)
        db.commit()
        raise HTTPException(status_code=403, detail="소속 조직이 없어 재고를 기록할 수 없습니다.")
    if product.domestic_stock_status == "unknown" or body.quantity is None:
        db.add(InventoryMovement(
            product_id=product.id,
            quantity_before=None,
            quantity_after=None,
            reason=body.reason,
            result="거부",
            actor_id=user.id,
        ))
        audit(db, "inventory", "거부", "미확인 재고를 임의 수량으로 바꾸지 않습니다.", user, after={"handle": product.handle})
        db.commit()
        raise HTTPException(status_code=409, detail="미확인 재고를 임의 수량으로 바꾸지 않습니다.")
    raise HTTPException(status_code=409, detail="실사로 확인된 재고만 기록할 수 있습니다.")


@router.get("/audit")
def audits(db: Session = Depends(get_db), user: User = Depends(require_user("audit.read"))):
    query = select(AuditEvent).order_by(AuditEvent.at.desc()).limit(100)
    if user.role not in {"operator", "staff"}:
        if not user.organization_id or not allowed(user, "audit.read"):
            raise HTTPException(status_code=403, detail="감사기록을 볼 수 없습니다.")
        query = query.where(AuditEvent.organization_id == user.organization_id)
    rows = db.scalars(query).all()
    return [{
        "at": row.at.isoformat(),
        "role": row.actor_role,
        "action": row.action,
        "result": row.result,
        "reason": row.reason,
    } for row in rows]
