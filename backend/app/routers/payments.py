"""실결제 요청은 만들지 않는다. 카탈로그 상품은 가격과 재고가 비어 있으면 시험 기록만 남긴다."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product, User, WorkRecord
from app.security import audit, get_db, require_user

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
