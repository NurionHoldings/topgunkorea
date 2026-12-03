import secrets
from datetime import datetime, timedelta, timezone

import pyotp
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditEvent, Collection, Contract, ExchangeRate, Inventory, InventoryMovement, Organization, Product, RecoveryCode, Session as LoginSession, User, Warehouse
from app.rights import license_allows
from app.security import allowed, audit, get_db, hash_password, hash_token, new_token, require_user, session_expiry, verify_password

router = APIRouter(prefix="/api")

STEPS = ["submitted", "reviewing", "approved", "active"]


class LoginIn(BaseModel):
    email: str
    password: str
    totp: str | None = None
    recoveryCode: str | None = None


class PasswordIn(BaseModel):
    current: str
    next: str = Field(min_length=12)


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)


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
    reason: str


class SupplyIn(BaseModel):
    supplyPath: str = Field(min_length=2)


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


class ConfirmIn(BaseModel):
    productHandle: str
    warehouseName: str = Field(min_length=1)
    quantity: int = Field(ge=0)
    reason: str = Field(min_length=2)
    observed: bool = False


class MoveIn(BaseModel):
    productHandle: str
    delta: int
    expected: int = Field(ge=0)
    reason: str = Field(min_length=2)


class MemberIn(BaseModel):
    email: str
    password: str = Field(min_length=12)
    role: str


def org_view(item: Organization) -> dict:
    return {
        "id": item.id,
        "kind": item.kind,
        "legalName": item.legal_name,
        "businessNumber": item.business_number,
        "contactName": item.contact_name,
        "region": item.region,
        "status": item.status,
        "dataClass": item.data_class,
        "feePolicy": item.fee_policy or "미확정",
    }


def session_purpose(user: User) -> str:
    if user.must_change_password or (user.mfa_required and not user.mfa_confirmed):
        return "setup"
    return "full"


def login_view(user: User, token: str) -> dict:
    return {
        "token": token,
        "role": user.role,
        "email": user.email,
        "purpose": session_purpose(user),
        "mustChangePassword": user.must_change_password,
        "mfaConfirmed": user.mfa_confirmed,
    }


def open_full_session(db: Session, user: User, authorization: str | None) -> None:
    if session_purpose(user) != "full" or not authorization or not authorization.startswith("Bearer "):
        return
    token_hash = hash_token(authorization.removeprefix("Bearer ").strip())
    login = db.scalars(select(LoginSession).where(LoginSession.token_hash == token_hash)).one_or_none()
    if login:
        login.purpose = "full"


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"ok": True, "payment": False, "environment": get_settings().app_env, "database": "connected"}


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
    if user.mfa_confirmed:
        recovery = None
        if body.recoveryCode:
            recovery = db.scalars(select(RecoveryCode).where(
                RecoveryCode.user_id == user.id,
                RecoveryCode.code_hash == hash_token(body.recoveryCode),
                RecoveryCode.used_at.is_(None),
            )).one_or_none()
        totp_ok = bool(body.totp and user.totp_secret and pyotp.TOTP(user.totp_secret).verify(body.totp, valid_window=1))
        if recovery is None and not totp_ok:
            audit(db, "login", "거부", "다중인증 코드가 필요합니다.", user)
            db.commit()
            raise HTTPException(status_code=401, detail="다중인증 코드가 필요합니다.")
        if recovery is not None:
            recovery.used_at = now
    user.failed_attempts = 0
    user.locked_until = None
    token = new_token()
    db.add(LoginSession(user_id=user.id, token_hash=hash_token(token), expires_at=session_expiry(), purpose=session_purpose(user)))
    audit(db, "login", "허용", "로그인했습니다.", user)
    db.commit()
    return login_view(user, token)


@router.post("/auth/password")
def change_password(body: PasswordIn, authorization: str | None = Header(default=None), db: Session = Depends(get_db), user: User = Depends(require_user())):
    if not verify_password(body.current, user.password_hash):
        audit(db, "password", "거부", "현재 비밀번호가 올바르지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=401, detail="현재 비밀번호가 올바르지 않습니다.")
    if body.current == body.next:
        raise HTTPException(status_code=422, detail="새 비밀번호는 현재 비밀번호와 달라야 합니다.")
    user.password_hash = hash_password(body.next)
    user.must_change_password = False
    open_full_session(db, user, authorization)
    audit(db, "password", "허용", "비밀번호를 변경했습니다.", user)
    db.commit()
    return {"ok": True, "purpose": session_purpose(user)}


@router.post("/auth/mfa/setup")
def setup_mfa(db: Session = Depends(get_db), user: User = Depends(require_user())):
    if user.mfa_confirmed:
        raise HTTPException(status_code=409, detail="다중인증이 이미 설정되어 있습니다.")
    secret = pyotp.random_base32()
    user.totp_secret = secret
    user.mfa_required = True
    audit(db, "mfa.setup", "허용", "다중인증 설정을 시작했습니다.", user)
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="TOP GUN KOREA")
    return {"secret": secret, "otpauth": uri}


@router.post("/auth/mfa/confirm")
def confirm_mfa(body: CodeIn, authorization: str | None = Header(default=None), db: Session = Depends(get_db), user: User = Depends(require_user())):
    if not user.totp_secret or not pyotp.TOTP(user.totp_secret).verify(body.code, valid_window=1):
        audit(db, "mfa.confirm", "거부", "다중인증 코드가 올바르지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=401, detail="다중인증 코드가 올바르지 않습니다.")
    user.mfa_confirmed = True
    codes = [secrets.token_hex(4) for _ in range(8)]
    for code in codes:
        db.add(RecoveryCode(user_id=user.id, code_hash=hash_token(code)))
    open_full_session(db, user, authorization)
    audit(db, "mfa.confirm", "허용", "다중인증과 복구 코드를 발급했습니다.", user)
    db.commit()
    return {"ok": True, "purpose": session_purpose(user), "recoveryCodes": codes}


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
    return {
        "email": user.email,
        "role": user.role,
        "organizationId": user.organization_id,
        "purpose": session_purpose(user),
        "mustChangePassword": user.must_change_password,
        "mfaConfirmed": user.mfa_confirmed,
    }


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
        "supplyPath": row.supply_path,
        "imageStatus": row.image_status,
        "checkedAt": row.checked_at,
    } for row in rows]


@router.patch("/products/{handle}/supply-path")
def supply_path(handle: str, body: SupplyIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.supplyPath not in {"unspecified", "finished_import", "overseas_order", "licensed_manufacture", "oem", "odm", "label_application"}:
        raise HTTPException(status_code=422, detail="공급 구분이 올바르지 않습니다.")
    if body.supplyPath in {"licensed_manufacture", "oem", "odm", "label_application"}:
        audit(db, "supply-path", "거부", "국내 생산과 라벨 부착은 미국 본사 상품 행에 덮어쓰지 않습니다.", user, after={"handle": handle})
        db.commit()
        raise HTTPException(status_code=409, detail="국내 생산과 라벨 부착은 미국 본사 상품과 분리된 식별정보로만 기록합니다.")
    product = db.scalars(select(Product).where(Product.handle == handle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    price = product.us_price
    images = list(product.images or [])
    stock = product.domestic_stock_status
    product.supply_path = body.supplyPath
    product.us_price = price
    product.images = images
    product.domestic_stock_status = stock
    audit(db, "supply-path", "허용", "공급 구분만 기록했습니다. 가격, 이미지, 재고는 유지됩니다.", user, after={"handle": handle, "supplyPath": body.supplyPath})
    db.commit()
    return {"handle": handle, "supplyPath": product.supply_path, "domesticStockStatus": product.domestic_stock_status}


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
    if body.status == "approved" and product.supply_path in {"licensed_manufacture", "label_application"}:
        capability = "manufacture" if product.supply_path == "licensed_manufacture" else "label"
        if not license_allows(db, capability):
            audit(db, "domestic-sale", "거부", "공급 권한이 확인되기 전에는 이 판매를 승인하지 않습니다.", user, after={"handle": handle})
            db.commit()
            raise HTTPException(status_code=409, detail="공급 권한이 확인되기 전에는 이 판매를 승인하지 않습니다.")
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
    if body.status in {"approved", "active"} and item.data_class != "operational":
        audit(db, "organization.status", "거부", "검증용 조직은 실제 승인 조직으로 등록하지 않습니다.", user, organization_id=item.id)
        db.commit()
        raise HTTPException(status_code=409, detail="검증용 조직은 실제 승인 조직으로 등록하지 않습니다.")
    if body.status in {"approved", "active"} and get_settings().app_env != "production":
        audit(db, "organization.status", "거부", "검증 환경에서는 조직을 승인하지 않습니다.", user, organization_id=item.id)
        db.commit()
        raise HTTPException(status_code=409, detail="검증 환경에서는 조직을 승인하지 않습니다.")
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


@router.post("/inventory/confirm")
def confirm_inventory(body: ConfirmIn, db: Session = Depends(get_db), user: User = Depends(require_user("inventory.write"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    if not body.observed:
        audit(db, "inventory.confirm", "거부", "실사 확인 없이 재고 수량을 기록하지 않습니다.", user, after={"handle": product.handle})
        db.commit()
        raise HTTPException(status_code=409, detail="실사 확인 없이 재고 수량을 기록하지 않습니다.")
    warehouse = db.scalars(select(Warehouse).where(Warehouse.name == body.warehouseName.strip(), Warehouse.organization_id == user.organization_id)).one_or_none()
    if warehouse is None:
        warehouse = Warehouse(organization_id=user.organization_id, name=body.warehouseName.strip(), kind="counted")
        db.add(warehouse)
        db.flush()
    row = db.scalars(select(Inventory).where(Inventory.warehouse_id == warehouse.id, Inventory.product_id == product.id)).one_or_none()
    before = row.quantity if row else None
    if row is None:
        row = Inventory(warehouse_id=warehouse.id, product_id=product.id, quantity=body.quantity, status="confirmed", version=1)
        db.add(row)
    else:
        row.quantity = body.quantity
        row.status = "confirmed"
        row.version += 1
    product.domestic_stock_status = "confirmed"
    db.add(InventoryMovement(product_id=product.id, quantity_before=before, quantity_after=body.quantity, reason=body.reason, result="허용", actor_id=user.id))
    audit(db, "inventory.confirm", "허용", body.reason, user, before={"quantity": before}, after={"handle": product.handle, "quantity": body.quantity})
    db.commit()
    return {"handle": product.handle, "quantity": body.quantity, "status": "confirmed"}


@router.post("/inventory/movements")
def move_inventory(body: MoveIn, db: Session = Depends(get_db), user: User = Depends(require_user("inventory.write"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle).with_for_update()).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    if product.domestic_stock_status != "confirmed":
        audit(db, "inventory.move", "거부", "확인되지 않은 재고는 입출고하지 않습니다.", user, after={"handle": product.handle})
        db.commit()
        raise HTTPException(status_code=409, detail="확인되지 않은 재고는 입출고하지 않습니다.")
    row = db.scalars(select(Inventory).where(Inventory.product_id == product.id, Inventory.status == "confirmed").with_for_update()).one_or_none()
    if row is None or row.quantity is None:
        raise HTTPException(status_code=409, detail="확인된 재고 행이 없습니다.")
    if row.quantity != body.expected:
        audit(db, "inventory.move", "거부", "다른 재고 변경과 충돌했습니다.", user, before={"quantity": row.quantity}, after={"expected": body.expected})
        db.commit()
        raise HTTPException(status_code=409, detail="다른 재고 변경과 충돌했습니다.")
    updated = row.quantity + body.delta
    if updated < 0:
        raise HTTPException(status_code=409, detail="재고가 0보다 작아집니다.")
    before = row.quantity
    row.quantity = updated
    row.version += 1
    db.add(InventoryMovement(inventory_id=row.id, product_id=product.id, quantity_before=before, quantity_after=updated, reason=body.reason, result="허용", actor_id=user.id))
    audit(db, "inventory.move", "허용", body.reason, user, before={"quantity": before}, after={"quantity": updated})
    db.commit()
    return {"quantity": updated, "version": row.version}


@router.post("/organizations/{org_id}/members")
def add_member(org_id: str, body: MemberIn, db: Session = Depends(get_db), user: User = Depends(require_user("org.approve"))):
    item = db.get(Organization, org_id)
    if item is None:
        raise HTTPException(status_code=404, detail="조직이 없습니다.")
    expected = {"regional": "regional", "dealer": "dealer", "vendor": "vendor"}.get(item.kind)
    if body.role in {"operator", "staff"} or body.role != expected:
        audit(db, "member", "거부", "이 조직에 상위 권한을 부여하지 않습니다.", user, organization_id=item.id)
        db.commit()
        raise HTTPException(status_code=403, detail="이 조직에 상위 권한을 부여하지 않습니다.")
    email = body.email.strip().lower()
    if db.scalars(select(User).where(User.email == email)).one_or_none():
        raise HTTPException(status_code=409, detail="이미 등록된 이메일입니다.")
    db.add(User(email=email, password_hash=hash_password(body.password), role=body.role, organization_id=item.id))
    audit(db, "member", "허용", "조직 범위의 계정을 만들었습니다.", user, organization_id=item.id, after={"email": email, "role": body.role})
    db.commit()
    return {"email": email, "role": body.role}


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
