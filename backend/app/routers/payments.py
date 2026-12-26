"""실결제 요청은 만들지 않는다. 시험 상품만 로컬 결제 모듈에 연결한다."""

import os
import threading
import uuid

_LEDGER_LOCK = threading.Lock()

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.arkaon_core import link_cancel, link_payment
from app.models import Product, User, WorkRecord
from app.security import audit, get_db, require_user

TEST_SKU = "TGK-TEST-PG"
TEST_UNIT_KRW = 10000

router = APIRouter(prefix="/api/payments")


class PrepareIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    productHandle: str
    quantity: int = 1
    clientAmount: int | None = None
    buyerName: str | None = None
    phone: str | None = None
    address: str | None = None
    discount: int = 0


@router.post("/prepare")
def prepare(body: PrepareIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.write"))):
    if body.buyerName or body.phone or body.address:
        audit(db, "payment-prepare", "거부", "개인정보 수집은 이번 단계에서 열지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="개인정보 수집은 이번 단계에서 열지 않습니다.")
    if body.discount:
        audit(db, "payment-prepare", "거부", "등록된 할인이 없습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="등록된 할인이 없습니다.")
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    if body.quantity < 1:
        raise HTTPException(status_code=422, detail="수량은 1 이상이어야 합니다.")
    if body.clientAmount is not None:
        reason = "클라이언트 금액은 서버에 확인된 국내 판매가와 다릅니다."
    elif product.domestic_stock_status != "confirmed":
        reason = "판매 가능 수량이 확인되지 않았습니다."
    else:
        reason = "국내 판매가격과 라이선스가 확인되지 않았습니다."
    db.add(WorkRecord(
        kind="test-order",
        subject=product.handle,
        payload={"ready": False, "externalCall": False, "moneyMoved": False, "scriptRequested": False, "reason": reason},
        actual=False,
        applied=False,
    ))
    audit(db, "payment-prepare", "거부", reason, user, after={"handle": product.handle, "externalCall": False})
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


class CartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str
    option: str = "TEST"
    quantity: int


class CheckoutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    clientRequestId: str
    clientAmount: int
    currency: str = "KRW"


class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mchtTrdNo: str
    amount: int


def _latest(db: Session, kind: str, subject: str) -> WorkRecord | None:
    return db.scalars(
        select(WorkRecord).where(WorkRecord.kind == kind, WorkRecord.subject == subject).order_by(WorkRecord.created_at.desc())
    ).first()


def _server_amount(quantity: int) -> int:
    return TEST_UNIT_KRW * quantity


@router.get("/readiness")
def readiness(user: User = Depends(require_user("sales.read"))):
    merchant = bool(os.environ.get("HECTO_MCHT_ID", "").strip())
    encryption = bool(os.environ.get("HECTO_ENCRYPTION_KEY", "").strip())
    digest = bool(os.environ.get("HECTO_HASH_KEY", "").strip())
    noti = os.environ.get("HECTO_NOTI_URL", "").strip()
    return {
        "provider": "hecto",
        "mode": os.environ.get("PAYMENT_MODE", "disabled"),
        "merchantRegistered": merchant,
        "encryptionKeyRegistered": encryption,
        "hashKeyRegistered": digest,
        "notiUrlHttps": noti.startswith("https://"),
        "methodsApproved": False,
        "externalCallBlocked": True,
        "settingsComplete": merchant and encryption and digest and noti.startswith("https://"),
        "connectionApproved": False,
        "liveEnabled": False,
        "officialCompatibilityConfirmed": False,
        "operator": user.role,
        "unconfirmed": [
            "공식 암호문 테스트 벡터",
            "encCd 필수 여부",
            "License Key와 hashKey의 동일 여부",
            "결제수단별 추가 필드",
        ],
    }


@router.post("/test-cart")
def save_cart(body: CartIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.write"))):
    if body.sku != TEST_SKU:
        raise HTTPException(status_code=404, detail="시험 상품이 아닙니다.")
    if db.scalars(select(Product).where(Product.handle == body.sku)).first() is not None:
        raise HTTPException(status_code=409, detail="카탈로그 상품은 시험 주문에 넣지 않습니다.")
    if body.quantity < 1:
        raise HTTPException(status_code=422, detail="수량은 1 이상이어야 합니다.")
    amount = _server_amount(body.quantity)
    db.add(WorkRecord(
        kind="test-cart",
        subject=user.id,
        payload={
            "sku": TEST_SKU,
            "option": body.option,
            "quantity": body.quantity,
            "unitAmount": TEST_UNIT_KRW,
            "shipping": 0,
            "discount": 0,
            "amount": amount,
            "currency": "KRW",
            "actual": False,
            "companyRecord": False,
        },
        actual=False,
        applied=False,
    ))
    db.commit()
    return {"sku": TEST_SKU, "option": body.option, "quantity": body.quantity, "amount": amount, "currency": "KRW", "actual": False}


@router.get("/test-cart")
def read_cart(db: Session = Depends(get_db), user: User = Depends(require_user("sales.read"))):
    row = _latest(db, "test-cart", user.id)
    if row is None:
        return {"sku": None, "amount": None, "actual": False}
    return {**row.payload, "actual": False}


@router.post("/test-checkout")
def test_checkout(body: CheckoutIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.write"))):
    with _LEDGER_LOCK:
        return _test_checkout(body, db, user)


def _test_checkout(body: CheckoutIn, db: Session, user: User):
    if body.currency != "KRW":
        raise HTTPException(status_code=409, detail="시험 결제 통화는 KRW만 받습니다.")
    if not body.clientRequestId.strip():
        raise HTTPException(status_code=422, detail="중복 방지 식별자가 없습니다.")
    existing = _latest(db, "test-trade", body.clientRequestId)
    if existing is not None and existing.payload.get("connected"):
        return {**existing.payload, "duplicate": True, "actual": False, "externalCall": False}
    cart = _latest(db, "test-cart", user.id)
    if cart is None or cart.payload.get("sku") != TEST_SKU:
        raise HTTPException(status_code=409, detail="시험 장바구니가 없습니다.")
    amount = int(cart.payload["amount"])
    if body.clientAmount != amount:
        raise HTTPException(status_code=409, detail="클라이언트 금액은 서버 계산 금액과 다릅니다.")
    order_no = f"TGKTEST{uuid.uuid4().hex[:12].upper()}"
    linked = link_payment({
        "sku": TEST_SKU,
        "amount": amount,
        "mchtTrdNo": order_no,
        "clientRequestId": body.clientRequestId,
    })
    stored = {
        "sku": TEST_SKU,
        "option": cart.payload.get("option"),
        "quantity": cart.payload.get("quantity"),
        "amount": amount,
        "currency": "KRW",
        "mchtTrdNo": linked.get("mchtTrdNo"),
        "requestId": linked.get("requestId"),
        "version": linked.get("version"),
        "engine": linked.get("engine"),
        "status": linked.get("status"),
        "checkout": linked.get("checkout"),
        "connected": linked["connected"],
        "externalCall": False,
        "moneyMoved": False,
        "scriptRequested": False,
        "realSettlement": False,
        "refunded": 0,
        "actual": False,
        "companyRecord": False,
        "officialCompatibilityConfirmed": False,
        "reason": linked["reason"],
    }
    db.add(WorkRecord(kind="test-trade", subject=body.clientRequestId, payload=stored, actual=False, applied=False))
    audit(db, "test-checkout", "기록" if linked["connected"] else "거부", linked["reason"], user, after={"externalCall": False, "amount": amount})
    db.commit()
    if not linked["connected"]:
        raise HTTPException(status_code=409, detail=linked["reason"])
    return {**stored, "duplicate": False}


@router.post("/test-cancel")
def test_cancel(body: CancelIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.write"))):
    with _LEDGER_LOCK:
        return _test_cancel(body, db, user)


def _test_cancel(body: CancelIn, db: Session, user: User):
    rows = db.scalars(select(WorkRecord).where(WorkRecord.kind == "test-trade").order_by(WorkRecord.created_at.desc())).all()
    row = next((item for item in rows if (item.payload or {}).get("mchtTrdNo") == body.mchtTrdNo and item.payload.get("connected")), None)
    if row is None:
        raise HTTPException(status_code=404, detail="시험 거래가 없습니다.")
    refunded = int(row.payload.get("refunded") or 0)
    amount = int(row.payload["amount"])
    if body.amount <= 0 or refunded + body.amount > amount:
        raise HTTPException(status_code=409, detail="취소 가능한 금액을 넘습니다.")
    checkout = row.payload.get("checkout") or {}
    linked = link_cancel({
        "mchtTrdNo": body.mchtTrdNo,
        "amount": body.amount,
        "trdDt": checkout.get("trdDt") or "",
        "trdTm": checkout.get("trdTm") or "",
    })
    if not linked["connected"]:
        raise HTTPException(status_code=409, detail=linked["reason"])
    updated = {**row.payload, "refunded": refunded + body.amount, "externalCall": False, "moneyMoved": False, "actual": False}
    updated["status"] = "REFUNDED" if updated["refunded"] == amount else "PARTIALLY_REFUNDED"
    db.add(WorkRecord(kind="test-trade", subject=row.subject, payload=updated, actual=False, applied=False))
    audit(db, "test-cancel", "기록", "시험 취소는 원장에만 남고 외부 통신은 하지 않습니다.", user, after={"externalCall": False})
    db.commit()
    return {"status": updated["status"], "refunded": updated["refunded"], "externalCall": False, "moneyMoved": False, "endpoint": None}
