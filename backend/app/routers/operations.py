import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.arkaon_core import discover_core, link_commerce, probe_core
from app.korea_store import save_original
from app.config import get_settings
from app.models import (
    ArkaonEvent,
    ArkaonProposal,
    Collection,
    DesignCandidate,
    DomesticProduct,
    ImportProposal,
    KoreaAsset,
    KoreaCollectionLink,
    ProductMatch,
    Inventory,
    LabelAsset,
    LabelUse,
    LicenseContract,
    LicenseGrant,
    Manufacturer,
    Placement,
    PlacementEvent,
    Product,
    ProductionPlan,
    SalesCheck,
    SimilarityFailure,
    User,
    Warehouse,
)
from app.rights import CAPABILITIES, license_allows
from app.security import audit, get_db, require_user

router = APIRouter(prefix="/api")

SUPPLY_PATHS = {"finished_import", "licensed_manufacture", "label_application"}
STAGES = {"idea", "sample", "quality", "hq_review", "production_review"}
EVENT_KINDS = {"impression", "select", "reject", "cart", "order", "payment"}
VISION = {
    "method": "dhash-64",
    "basis": "대표 목록 이미지를 9×8로 맞춘 뒤 회색조로 바꾸고, 각 칸을 오른쪽 칸과 비교한 64비트입니다. 이 값은 사진 해시 유사도이며 상품 디자인 확률이 아닙니다.",
    "productMethod": "foreground-silhouette-color",
    "productMethodPromoted": False,
    "threshold": 0.75,
    "limit": 4,
    "secondary": {"design": 30, "size": 25, "color": 15, "price": 20, "material": 10},
    "bands": [
        {"from": 0.95, "label": "동일 또는 매우 유사한 디자인 후보"},
        {"from": 0.85, "label": "우선 추천 후보"},
        {"from": 0.75, "label": "일반 유사상품 후보"},
    ],
    "identityProof": False,
    "designRightsProof": False,
    "body": {
        "connected": False,
        "auth": "Bearer 세션만 사용합니다. 아르카온 본체용 비밀키는 저장소에 두지 않습니다.",
        "writes": "본체 응답만으로 추천 기준, 가격, 재고, 라이선스 권한을 바꾸지 않습니다.",
    },
}


class LicenseIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class GrantIn(BaseModel):
    state: str
    scope: str | None = None
    startsOn: str | None = None
    endsOn: str | None = None
    approverName: str | None = None
    evidenceRef: str | None = None


class DesignIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    note: str | None = None


class ManufacturerIn(BaseModel):
    legalName: str = Field(min_length=1, max_length=200)
    country: str | None = None


class PlanIn(BaseModel):
    supplyPath: str
    designCandidateId: str | None = None
    productHandle: str | None = None
    manufacturerId: str | None = None
    country: str | None = None
    fabric: str | None = None
    trims: str | None = None
    manufacturingCost: float | None = None
    plannedQuantity: int | None = None
    stage: str = "idea"


class LabelIn(BaseModel):
    kind: str
    version: str = Field(min_length=1, max_length=80)
    artworkRef: str | None = None


class LabelPlanIn(BaseModel):
    spec: str | None = None
    position: str | None = None
    originCountry: str | None = None
    qualityMark: str | None = None


class ApplyIn(BaseModel):
    assetId: str | None = None
    productHandle: str | None = None


class CartIn(BaseModel):
    productHandle: str
    color: str | None = None
    size: str | None = None
    explicitChoice: bool = False


class EventIn(BaseModel):
    kind: str
    sourceHandle: str | None = None
    targetHandle: str | None = None
    similarity: float | None = None


class FailureIn(BaseModel):
    sourceHandle: str
    candidateHandle: str
    similarity: float | None = None
    note: str = Field(min_length=1)


class ProposalIn(BaseModel):
    summary: str = Field(min_length=1)
    changesPrice: bool = False
    changesStock: bool = False
    changesPayment: bool = False
    changesLicense: bool = False
    operatorApproved: bool = False
    verified: bool = False


def grant_view(item: LicenseGrant) -> dict:
    return {
        "capability": item.capability,
        "scope": item.scope,
        "state": item.state,
        "startsOn": item.starts_on.isoformat() if item.starts_on else None,
        "endsOn": item.ends_on.isoformat() if item.ends_on else None,
        "approverName": item.approver_name,
        "evidenceRef": item.evidence_ref,
        "effective": license_allows_one(item),
    }


def license_allows_one(item: LicenseGrant) -> bool:
    today = datetime.now(timezone.utc).date()
    start = item.starts_on
    end = item.ends_on
    if hasattr(start, "date"):
        start = start.date()
    if hasattr(end, "date") and not hasattr(end, "year"):
        end = end.date()
    return bool(item.state == "granted" and item.approver_name and item.evidence_ref and start and end and start <= today <= end)


def contract_view(db: Session, item: LicenseContract) -> dict:
    grants = db.scalars(select(LicenseGrant).where(LicenseGrant.contract_id == item.id).order_by(LicenseGrant.capability)).all()
    return {
        "id": item.id,
        "title": item.title,
        "status": item.status,
        "startsOn": item.starts_on.isoformat() if item.starts_on else None,
        "endsOn": item.ends_on.isoformat() if item.ends_on else None,
        "approverName": item.approver_name,
        "evidenceRef": item.evidence_ref,
        "grants": [grant_view(grant) for grant in grants],
    }


def purchasable(db: Session, product: Product) -> bool:
    if product.domestic_sale_status != "approved" or product.domestic_stock_status != "confirmed":
        return False
    quantity = db.scalar(select(func.sum(Inventory.quantity)).where(Inventory.product_id == product.id, Inventory.status == "confirmed"))
    return bool(quantity and quantity > 0)


def record_check(db: Session, product: Product, body: CartIn, result: str, reason: str) -> None:
    db.add(SalesCheck(
        product_id=product.id,
        color=body.color,
        size=body.size,
        explicit_choice=body.explicitChoice,
        domestic_stock_status=product.domestic_stock_status,
        us_price=product.us_price,
        domestic_price=None,
        result=result,
        reason=reason,
    ))


@router.get("/licenses")
def licenses(db: Session = Depends(get_db), user: User = Depends(require_user("license.read"))):
    rows = db.scalars(select(LicenseContract).order_by(LicenseContract.created_at)).all()
    return [contract_view(db, row) for row in rows]


@router.post("/licenses")
def create_license(body: LicenseIn, db: Session = Depends(get_db), user: User = Depends(require_user("license.write"))):
    item = LicenseContract(title=body.title.strip(), status="unspecified")
    db.add(item)
    db.flush()
    for capability in CAPABILITIES:
        db.add(LicenseGrant(contract_id=item.id, capability=capability, state="unconfirmed"))
    audit(db, "license", "허용", "미확정 권한 구조를 기록했습니다.", user, after={"id": item.id, "status": "unspecified"})
    db.commit()
    return contract_view(db, item)


@router.post("/licenses/activation")
def activate_license(db: Session = Depends(get_db), user: User = Depends(require_user("license.write"))):
    audit(db, "license", "거부", "라이선스 계약과 권한은 독립 검증 전에 활성화하지 않습니다.", user)
    db.commit()
    raise HTTPException(status_code=409, detail="라이선스 계약과 권한은 독립 검증 전에 활성화하지 않습니다.")


@router.patch("/licenses/{contract_id}/grants/{capability}")
def update_grant(contract_id: str, capability: str, body: GrantIn, db: Session = Depends(get_db), user: User = Depends(require_user("license.write"))):
    if capability not in CAPABILITIES:
        raise HTTPException(status_code=422, detail="권한 항목이 올바르지 않습니다.")
    grant = db.scalars(select(LicenseGrant).where(LicenseGrant.contract_id == contract_id, LicenseGrant.capability == capability)).one_or_none()
    if grant is None:
        raise HTTPException(status_code=404, detail="권한 항목이 없습니다.")
    if body.state == "granted":
        audit(db, "license", "거부", "라이선스 권한은 독립 검증 전에 활성화하지 않습니다.", user, after={"capability": capability})
        db.commit()
        raise HTTPException(status_code=409, detail="라이선스 권한은 독립 검증 전에 활성화하지 않습니다.")
    if body.state not in {"unconfirmed", "expired", "revoked"}:
        raise HTTPException(status_code=422, detail="권한 상태가 올바르지 않습니다.")
    grant.state = body.state
    grant.scope = body.scope
    grant.approver_name = body.approverName
    grant.evidence_ref = body.evidenceRef
    audit(db, "license", "허용", "활성 권한이 아닌 상태만 기록했습니다.", user, after={"capability": capability, "state": body.state})
    db.commit()
    return grant_view(grant)


@router.get("/design-candidates")
def design_candidates(db: Session = Depends(get_db), user: User = Depends(require_user("production.read"))):
    rows = db.scalars(select(DesignCandidate).order_by(DesignCandidate.created_at)).all()
    return [{"id": row.id, "title": row.title, "note": row.note, "status": row.status} for row in rows]


@router.post("/design-candidates")
def create_design(body: DesignIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = DesignCandidate(title=body.title.strip(), note=body.note, status="draft")
    db.add(item)
    audit(db, "design", "허용", "상품기획 후보를 기록했습니다. 생산 지시는 포함되지 않습니다.", user)
    db.commit()
    return {"id": item.id, "status": item.status}


@router.post("/manufacturers")
def create_manufacturer(body: ManufacturerIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = Manufacturer(legal_name=body.legalName.strip(), country=body.country, status="submitted")
    db.add(item)
    audit(db, "manufacturer", "허용", "생산업체 후보를 접수 상태로 기록했습니다.", user)
    db.commit()
    return {"id": item.id, "status": item.status}


@router.get("/production-plans")
def production_plans(supplyPath: str = "", db: Session = Depends(get_db), user: User = Depends(require_user("production.read"))):
    query = select(ProductionPlan).order_by(ProductionPlan.created_at)
    if supplyPath:
        query = query.where(ProductionPlan.supply_path == supplyPath)
    rows = db.scalars(query).all()
    return [{
        "id": row.id,
        "supplyPath": row.supply_path,
        "stage": row.stage,
        "country": row.country,
        "fabric": row.fabric,
        "trims": row.trims,
        "manufacturingCost": float(row.manufacturing_cost) if row.manufacturing_cost is not None else None,
        "plannedQuantity": row.planned_quantity,
    } for row in rows]


@router.post("/production-plans")
def create_plan(body: PlanIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.supplyPath not in SUPPLY_PATHS or body.stage not in STAGES:
        raise HTTPException(status_code=422, detail="공급 구분 또는 절차 단계가 올바르지 않습니다.")
    product_id = None
    if body.productHandle:
        product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
        if product is None:
            raise HTTPException(status_code=404, detail="상품이 없습니다.")
        product_id = product.id
    item = ProductionPlan(
        design_candidate_id=body.designCandidateId,
        product_id=product_id,
        supply_path=body.supplyPath,
        manufacturer_id=body.manufacturerId,
        country=body.country,
        fabric=body.fabric,
        trims=body.trims,
        manufacturing_cost=body.manufacturingCost,
        planned_quantity=body.plannedQuantity,
        stage=body.stage,
    )
    db.add(item)
    audit(db, "production-plan", "허용", "생산 계획만 기록했습니다. 생산 지시는 내리지 않습니다.", user, after={"supplyPath": body.supplyPath, "stage": body.stage})
    db.commit()
    return {"id": item.id, "supplyPath": item.supply_path, "stage": item.stage}


@router.post("/production-orders")
def production_order(db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    reason = "계약 권한이 확인되기 전에는 생산 지시를 내리지 않습니다." if not license_allows(db, "manufacture") else "권한이 있어도 이 단계에서는 실제 생산 지시를 내리지 않습니다."
    audit(db, "production-order", "거부", reason, user)
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


@router.get("/labels")
def labels(db: Session = Depends(get_db), user: User = Depends(require_user("label.read"))):
    rows = db.scalars(select(LabelAsset).order_by(LabelAsset.created_at)).all()
    return [{"id": row.id, "kind": row.kind, "version": row.version, "status": row.status, "artworkRef": row.artwork_ref} for row in rows]


@router.post("/labels")
def create_label(body: LabelIn, db: Session = Depends(get_db), user: User = Depends(require_user("label.write"))):
    if body.kind not in {"logo", "label"}:
        raise HTTPException(status_code=422, detail="라벨 종류가 올바르지 않습니다.")
    if body.artworkRef:
        audit(db, "label", "거부", "라벨 도안은 승인 없이 등록하지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="라벨 도안은 승인 없이 등록하지 않습니다.")
    item = LabelAsset(kind=body.kind, version=body.version.strip(), status="unapproved", artwork_ref=None)
    db.add(item)
    audit(db, "label", "허용", "미승인 버전 칸만 기록했습니다.", user, after={"kind": body.kind, "version": body.version})
    db.commit()
    return {"id": item.id, "status": item.status}


@router.post("/labels/{asset_id}/plans")
def plan_label(asset_id: str, body: LabelPlanIn, db: Session = Depends(get_db), user: User = Depends(require_user("label.write"))):
    asset = db.get(LabelAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="라벨 버전이 없습니다.")
    item = LabelUse(
        asset_id=asset.id,
        spec=body.spec,
        position=body.position,
        origin_country=body.originCountry,
        quality_mark=body.qualityMark,
        status="not_applied",
    )
    db.add(item)
    audit(db, "label", "허용", "라벨 규격은 미적용 상태로만 기록했습니다.", user, after={"assetId": asset.id, "status": "not_applied"})
    db.commit()
    return {"id": item.id, "status": item.status}


@router.post("/labels/{asset_id}/approve")
def approve_label(asset_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("label.write"))):
    audit(db, "label", "거부", "라벨은 사용 권한 확인 전에 승인하지 않습니다.", user, after={"assetId": asset_id})
    db.commit()
    raise HTTPException(status_code=409, detail="라벨은 사용 권한 확인 전에 승인하지 않습니다.")


@router.post("/labels/apply")
def apply_label(body: ApplyIn, db: Session = Depends(get_db), user: User = Depends(require_user("label.write"))):
    reason = "라벨 사용 권한이 확인되지 않았고 승인된 라벨이 없어 상품에 적용하지 않습니다."
    audit(db, "label-apply", "거부", reason, user, after={"assetId": body.assetId, "productHandle": body.productHandle})
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


@router.post("/sales/reconfirm")
def reconfirm(body: CartIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.read"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    allowed = purchasable(db, product)
    reason = "국내 판매 승인과 확인 재고가 있습니다." if allowed else "주문 직전 재고와 국내 판매가격이 확인되지 않았습니다."
    record_check(db, product, body, "ready" if allowed else "refused", reason)
    db.commit()
    return {
        "handle": product.handle,
        "purchasable": allowed,
        "domesticStock": product.domestic_stock_status,
        "usPrice": float(product.us_price) if product.us_price is not None else None,
        "domesticPrice": None,
        "otherChannels": [],
        "payment": False,
        "reason": reason,
    }


@router.post("/sales/cart")
def cart(body: CartIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.write"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    if not body.explicitChoice:
        reason = "고객이 상품을 명시적으로 선택하기 전에는 장바구니에 담지 않습니다."
    elif not purchasable(db, product):
        reason = "주문 직전 재고와 국내 판매가격이 확인되지 않았습니다."
    else:
        reason = "국내 판매가격이 확인되지 않아 장바구니에 연결하지 않습니다."
    record_check(db, product, body, "refused", reason)
    audit(db, "cart", "거부", reason, user, after={"handle": product.handle})
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


@router.post("/sales/checkout")
def checkout(db: Session = Depends(get_db), user: User = Depends(require_user("sales.write"))):
    audit(db, "checkout", "거부", "결제와 정산은 보류입니다.", user)
    db.commit()
    raise HTTPException(status_code=409, detail="결제와 정산은 보류입니다.")


@router.get("/sales/channels")
def channels(handle: str = "", db: Session = Depends(get_db), user: User = Depends(require_user("sales.read"))):
    return {"handle": handle, "channels": [], "reason": "등록된 다른 판매처가 없습니다."}


@router.get("/arkaon/contract")
def arkaon_contract(user: User = Depends(require_user("arkaon.read"))):
    return VISION


@router.get("/arkaon/metrics")
def metrics(db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.read"))):
    counts = {kind: db.scalar(select(func.count()).select_from(ArkaonEvent).where(ArkaonEvent.kind == kind)) or 0 for kind in EVENT_KINDS}
    impressions = counts["impression"]
    selections = counts["select"]
    return {
        **counts,
        "selectionRate": None if impressions == 0 else selections / impressions,
        "conversionRate": None if selections == 0 else counts["order"] / selections,
        "lostSales": None,
        "lostSalesReason": "품절 수요가 집계되지 않았습니다.",
        "failures": db.scalar(select(func.count()).select_from(SimilarityFailure)) or 0,
        "proposals": db.scalar(select(func.count()).select_from(ArkaonProposal)) or 0,
        "appliedProposals": db.scalar(select(func.count()).select_from(ArkaonProposal).where(ArkaonProposal.applied.is_(True))) or 0,
    }


@router.post("/arkaon/events")
def create_event(body: EventIn, db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.write"))):
    if body.kind not in EVENT_KINDS:
        raise HTTPException(status_code=422, detail="기록 종류가 올바르지 않습니다.")
    result = "hold" if body.kind == "payment" else "recorded"
    db.add(ArkaonEvent(
        kind=body.kind,
        source_handle=body.sourceHandle,
        target_handle=body.targetHandle,
        similarity=body.similarity,
        result=result,
    ))
    audit(db, "arkaon-event", "허용", "추천 행동을 기록했습니다. 가격과 재고는 바꾸지 않습니다.", user, after={"kind": body.kind})
    db.commit()
    return {"recorded": True, "applied": False, "result": result}


@router.post("/arkaon/failures")
def create_failure(body: FailureIn, db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.write"))):
    db.add(SimilarityFailure(
        source_handle=body.sourceHandle,
        candidate_handle=body.candidateHandle,
        similarity=body.similarity,
        note=body.note.strip(),
    ))
    audit(db, "similarity-failure", "허용", "이미지 판단 실패 사례를 기록했습니다.", user)
    db.commit()
    return {"recorded": True, "applied": False}


@router.post("/arkaon/proposals")
def create_proposal(body: ProposalIn, db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.write"))):
    item = ArkaonProposal(
        summary=body.summary.strip(),
        changes_price=body.changesPrice,
        changes_stock=body.changesStock,
        changes_payment=body.changesPayment,
        changes_license=body.changesLicense,
        operator_approved=body.operatorApproved,
        verified=body.verified,
        applied=False,
    )
    db.add(item)
    audit(db, "arkaon-proposal", "허용", "추천 개선안을 기록했습니다. 자동 반영하지 않습니다.", user)
    db.commit()
    return {"id": item.id, "applied": False}


def evaluation_report() -> dict | None:
    path = Path(__file__).resolve().parents[3] / "data" / "vision-eval.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def learning_reason() -> str:
    report = evaluation_report()
    if report is None or not report.get("improvedOnEvaluation"):
        return "독립 평가가 개선을 입증하지 않아 추천 기준을 바꾸지 않습니다."
    return "독립 평가가 있어도 운영자 승인 전에는 추천 기준을 바꾸지 않습니다."


@router.post("/arkaon/apply")
def apply_learning(db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.write"))):
    reason = learning_reason()
    audit(db, "arkaon-apply", "거부", reason, user)
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


@router.post("/arkaon/proposals/{proposal_id}/apply")
def apply_proposal(proposal_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.write"))):
    item = db.get(ArkaonProposal, proposal_id)
    if item is None:
        raise HTTPException(status_code=404, detail="개선안이 없습니다.")
    if item.changes_price or item.changes_stock or item.changes_payment or item.changes_license:
        reason = "상품가격, 재고, 결제금액, 라이선스 권한은 추천 학습으로 바꾸지 않습니다."
    else:
        reason = learning_reason()
    audit(db, "arkaon-apply", "거부", reason, user, after={"id": item.id})
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


class DomesticIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    supplyPath: str
    sourceHandle: str | None = None
    usPrice: float | None = None
    images: list | None = None


@router.get("/arkaon/core")
def arkaon_core(user: User = Depends(require_user("arkaon.read"))):
    return probe_core()


@router.get("/arkaon/platforms/{platform_id}")
def platform_boundary(platform_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.read"))):
    if platform_id != get_settings().arkaon_platform_id:
        audit(db, "arkaon-platform", "거부", "다른 플랫폼의 비공개 정보는 제공하지 않습니다.", user, after={"platformId": platform_id})
        db.commit()
        raise HTTPException(status_code=403, detail="다른 플랫폼의 고객, 계약, 가격, 매출 정보는 제공하지 않습니다.")
    return {"platformId": platform_id, "customers": None, "contracts": None, "prices": None, "revenue": None}


@router.get("/arkaon/evaluation")
def arkaon_evaluation(user: User = Depends(require_user("arkaon.read"))):
    report = evaluation_report()
    if report is None:
        return {"recorded": False, "applied": False, "submittedForApproval": False, "coreConnected": False}
    return {
        "recorded": True,
        "pairs": report.get("pairs"),
        "trainPairs": report.get("trainPairs"),
        "evaluationPairs": report.get("evaluationPairs"),
        "dhashAt75": report.get("dhashAt75", {}).get("evaluation"),
        "productLocal": report.get("productLocal", {}).get("evaluation"),
        "improvedOnEvaluation": report.get("improvedOnEvaluation"),
        "submittedForApproval": report.get("submittedForApproval"),
        "applied": False,
        "reason": report.get("reason"),
        "falseFriends": report.get("falseFriends"),
        "coreConnected": False,
    }


@router.get("/staging/readiness")
def staging_readiness(db: Session = Depends(get_db), user: User = Depends(require_user("catalog.read"))):
    db.execute(select(func.count()).select_from(Product))
    return {
        "renderApplied": False,
        "paidResourcesCreated": False,
        "costApproved": False,
        "ephemeralDisk": "Render 웹 서비스의 기본 디스크는 재시작과 재배포 때 사진이 사라집니다.",
        "monthlyEstimateUsd": {
            "workspaceHobby": 0,
            "webStarter": 7,
            "postgresBasic256": 6,
            "postgresStorage1Gb": 0.30,
            "persistentDisk1Gb": 0.25,
            "source": "https://render.com/pricing",
            "notProvisioned": True,
        },
        "databaseResponding": True,
        "renderDatabaseCreated": False,
        "previewApiBaseConfigured": False,
        "arkaonCoreConfigured": bool(get_settings().arkaon_core_url.strip()),
        "mfa": "첫 로그인에서 비밀번호 변경과 다중인증 확인이 필요합니다.",
        "backup": "python -m app.backup export|restore",
        "productionDeploy": False,
    }


@router.post("/sales/resolve")
def resolve_sale(body: CartIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.read"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    found = db.execute(
        select(Inventory, Warehouse)
        .join(Warehouse, Inventory.warehouse_id == Warehouse.id)
        .where(Inventory.product_id == product.id, Inventory.status == "confirmed", Inventory.quantity > 0)
    ).all()
    warehouses = [{"name": warehouse.name, "quantity": inventory.quantity} for inventory, warehouse in found]
    if not body.explicitChoice:
        reason = "고객이 명시적으로 선택하기 전에는 주문 후보로 넘기지 않습니다."
    elif not warehouses:
        reason = "같은 상품의 확인 재고가 없습니다. 다른 판매처는 등록되어 있지 않습니다."
    else:
        reason = "확인 재고는 있으나 국내 판매가격이 없어 주문 후보로 넘기지 않습니다."
    return {
        "handle": product.handle,
        "sameProduct": warehouses,
        "otherChannels": [],
        "orderCandidate": False,
        "payment": False,
        "reason": reason,
    }


@router.post("/domestic-products")
def create_domestic_product(body: DomesticIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.supplyPath not in {"licensed_manufacture", "label_application", "oem", "odm"}:
        raise HTTPException(status_code=422, detail="국내 생산 구분이 올바르지 않습니다.")
    if body.sourceHandle or body.usPrice is not None or body.images:
        audit(db, "domestic-product", "거부", "미국 본사 상품의 이미지와 가격을 국내 생산 상품에 옮기지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="미국 본사 상품의 이미지와 가격을 국내 생산 상품에 옮기지 않습니다.")
    item = DomesticProduct(title=body.title.strip(), supply_path=body.supplyPath, us_price=None, images=[], source_handle=None)
    db.add(item)
    audit(db, "domestic-product", "허용", "국내 생산 식별정보만 기록했습니다. 생산 지시는 포함되지 않습니다.", user, after={"supplyPath": body.supplyPath})
    db.commit()
    return {"id": item.id, "supplyPath": item.supply_path, "usPrice": None, "images": [], "sourceHandle": None, "salePriceKrw": None, "country": item.country}


class MatchIn(BaseModel):
    usHandle: str
    domesticProductId: str
    basis: str = "operator"


class ImportIn(BaseModel):
    productHandle: str
    purpose: str
    quantity: int | None = None


@router.post("/matches")
def create_match(body: MatchIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.basis not in {"operator", "image"}:
        raise HTTPException(status_code=422, detail="매칭 근거가 올바르지 않습니다.")
    product = db.scalars(select(Product).where(Product.handle == body.usHandle)).one_or_none()
    domestic = db.get(DomesticProduct, body.domesticProductId)
    if product is None or domestic is None:
        raise HTTPException(status_code=404, detail="연결할 상품이 없습니다.")
    from app.studio_classify import families
    left = families(domestic.title)
    right = families(f"{product.title} {product.product_type or ''}")
    if left and right and left.isdisjoint(right):
        audit(db, "match", "거부", "상품 유형이 달라 대체 매칭으로 연결하지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="상품 유형이 달라 대체 매칭으로 연결하지 않습니다.")
    item = ProductMatch(us_product_id=product.id, domestic_product_id=domestic.id, status="proposed", basis=body.basis)
    db.add(item)
    audit(db, "match", "허용", "대응 상품 제안만 기록했습니다. 고객 화면에는 올리지 않습니다.", user)
    db.commit()
    return {"id": item.id, "status": "proposed", "customerVisible": False}


@router.post("/matches/{match_id}/approve")
def approve_match(match_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = db.get(ProductMatch, match_id)
    if item is None:
        raise HTTPException(status_code=404, detail="매칭이 없습니다.")
    domestic = db.get(DomesticProduct, item.domestic_product_id)
    ready = bool(domestic and domestic.country and domestic.images and domestic.sale_price_krw is not None)
    capability = {"oem": "oem", "odm": "odm", "label_application": "label"}.get(domestic.supply_path if domestic else "", "manufacture")
    if not ready or not license_allows(db, capability):
        audit(db, "match", "거부", "라이선스 권한과 국내 상품의 실제 이미지, 제조국, 판매가격이 확인되기 전에는 고객 화면에 올리지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="라이선스 권한과 국내 상품의 실제 이미지, 제조국, 판매가격이 확인되기 전에는 고객 화면에 올리지 않습니다.")
    raise HTTPException(status_code=409, detail="고객 화면 게시는 이 단계에서 열지 않습니다.")


@router.post("/matches/suggestions")
def match_suggestions(body: CartIn, db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.read"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    approved = db.scalar(select(func.count()).select_from(ProductMatch).where(ProductMatch.us_product_id == product.id, ProductMatch.status == "approved")) or 0
    return {"approved": approved, "proposals": [], "imageAuxiliary": True, "coreConnected": False}


@router.post("/imports")
def create_import(body: ImportIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.purpose not in {"display", "promo", "sample", "sale"}:
        raise HTTPException(status_code=422, detail="수입 목적이 올바르지 않습니다.")
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    item = ImportProposal(product_id=product.id, purpose=body.purpose, quantity=body.quantity, status="proposal", executed=False)
    db.add(item)
    audit(db, "import", "허용", "수입량 조정안만 기록했습니다. 발주는 실행하지 않습니다.", user)
    db.commit()
    return {"id": item.id, "executed": False}


@router.post("/imports/{proposal_id}/execute")
def execute_import(proposal_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    audit(db, "import", "거부", "실제 수입 발주는 운영자 승인 전 실행하지 않습니다.", user, after={"id": proposal_id})
    db.commit()
    raise HTTPException(status_code=409, detail="실제 수입 발주는 운영자 승인 전 실행하지 않습니다.")


@router.post("/sales/licensed-choice")
def licensed_choice(body: CartIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.write"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    approved = db.scalar(select(func.count()).select_from(ProductMatch).where(ProductMatch.us_product_id == product.id, ProductMatch.status == "approved")) or 0
    if not body.explicitChoice or approved == 0:
        audit(db, "licensed-choice", "거부", "승인된 국내 대응 상품을 고객이 명시적으로 선택하기 전에는 구매 상품을 바꾸지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="승인된 국내 대응 상품을 고객이 명시적으로 선택하기 전에는 구매 상품을 바꾸지 않습니다.")
    raise HTTPException(status_code=409, detail="결제 연결은 보류입니다.")


@router.get("/business/metrics")
def business_metrics(db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.read"))):
    return {
        "domesticSalesShare": None,
        "domesticConversionRate": None,
        "inventoryInvestmentKrw": None,
        "turnover": None,
        "averageDeliveryDays": None,
        "contributionMarginRate": None,
        "forecastAccuracy": None,
        "stockoutLoss": None,
        "approvedMatches": db.scalar(select(func.count()).select_from(ProductMatch).where(ProductMatch.status == "approved")) or 0,
        "reason": "국내 판매와 확정 원가가 없어 지표를 계산하지 않습니다.",
    }


@router.post("/arkaon/commerce/verify")
def verify_commerce(db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.read"))):
    found = link_commerce()
    audit(db, "arkaon-commerce", "허용" if found["connected"] else "거부", found["reason"], user, after={"connected": found["connected"]})
    db.commit()
    return found


@router.post("/arkaon/discover")
def arkaon_discover(db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.read"))):
    found = discover_core()
    audit(db, "arkaon-discover", "거부", found["reason"], user, after={"connected": False})
    db.commit()
    return found


SHOTS = {"front", "back", "side", "patch", "material", "label", "worn"}
MODES = {"us_only", "both", "korea_first", "korea_switch"}


class PlacementIn(BaseModel):
    usHandle: str
    domesticProductId: str | None = None
    mode: str


@router.post("/korea-assets")
async def upload_korea_asset(request: Request, role: str, domesticProductId: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if role not in SHOTS:
        raise HTTPException(status_code=422, detail="촬영 구분은 정면, 후면, 측면, 패치, 소재, 라벨, 착용 중 하나여야 합니다.")
    domestic = db.get(DomesticProduct, domesticProductId) if domesticProductId else None
    if domesticProductId and domestic is None:
        raise HTTPException(status_code=404, detail="국내 생산 상품이 없습니다.")
    data = await request.body()
    try:
        stored = save_original(data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if stored["storageKey"].startswith("catalog/"):
        raise HTTPException(status_code=409, detail="미국 본사 이미지 저장소에는 기록하지 않습니다.")
    existing = db.scalars(select(KoreaAsset).where(KoreaAsset.sha256 == stored["sha256"])).first()
    if existing is not None:
        return {"id": existing.id, "duplicate": True, "storageKey": existing.storage_key, "optimized": False, "public": False}
    item = KoreaAsset(domestic_product_id=domestic.id if domestic else None, role=role, sha256=stored["sha256"], storage_key=stored["storageKey"], byte_size=stored["byteSize"], optimized=False)
    db.add(item)
    audit(db, "korea-asset", "허용", "국내 생산 저장소에 원본 바이트를 보존했습니다. 공개 페이지에는 올리지 않습니다.", user, after={"role": role})
    db.commit()
    return {"id": item.id, "duplicate": False, "storageKey": item.storage_key, "optimized": False, "public": False}


@router.post("/korea-products/{domestic_id}/classify")
def classify_korea_product(domestic_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    domestic = db.get(DomesticProduct, domestic_id)
    if domestic is None:
        raise HTTPException(status_code=404, detail="국내 생산 상품이 없습니다.")
    text = domestic.title.lower()
    links = []
    for collection in db.scalars(select(Collection)).all():
        words = [word for word in collection.title.lower().replace("&", " ").split() if len(word) > 3]
        if collection.handle.replace("-", " ") in text or any(word in text for word in words):
            link = KoreaCollectionLink(domestic_product_id=domestic.id, collection_id=collection.id, confidence="proposed", reason=f"제목에 컬렉션 단어가 있습니다: {collection.title}")
            db.add(link)
            links.append({"handle": collection.handle, "confidence": "proposed"})
    review = not links
    audit(db, "classify", "허용" if links else "거부", "분류는 제안이며 홈페이지 배치로 적용하지 않습니다.", user)
    db.commit()
    return {"links": links, "review": review, "applied": False, "reason": "제목만으로는 컬렉션을 정하지 못해 운영자 검토로 남깁니다." if review else "제안만 기록했습니다."}


@router.post("/placements")
def create_placement(body: PlacementIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.mode not in MODES:
        raise HTTPException(status_code=422, detail="노출 방식이 올바르지 않습니다.")
    product = db.scalars(select(Product).where(Product.handle == body.usHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="미국 오리지널 상품이 없습니다.")
    if body.domesticProductId and db.get(DomesticProduct, body.domesticProductId) is None:
        raise HTTPException(status_code=404, detail="국내 생산 상품이 없습니다.")
    item = Placement(us_product_id=product.id, domestic_product_id=body.domesticProductId, mode=body.mode, status="draft", applied=False)
    db.add(item)
    db.flush()
    db.add(PlacementEvent(placement_id=item.id, action="draft", mode=body.mode))
    audit(db, "placement", "허용", "노출 방식은 초안으로만 저장했습니다.", user, after={"mode": body.mode})
    db.commit()
    return {"id": item.id, "mode": item.mode, "applied": False, "customerVisible": False}


@router.post("/placements/{placement_id}/apply")
def apply_placement(placement_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = db.get(Placement, placement_id)
    if item is None:
        raise HTTPException(status_code=404, detail="배치 초안이 없습니다.")
    audit(db, "placement", "거부", "승인된 매칭과 라이선스 권한이 없어 공개 페이지를 바꾸지 않습니다.", user, after={"id": placement_id})
    db.commit()
    raise HTTPException(status_code=409, detail="승인된 매칭과 라이선스 권한이 없어 공개 페이지를 바꾸지 않습니다.")


@router.post("/placements/{placement_id}/rollback")
def rollback_placement(placement_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = db.get(Placement, placement_id)
    if item is None:
        raise HTTPException(status_code=404, detail="배치 초안이 없습니다.")
    product = db.get(Product, item.us_product_id)
    before = {"price": str(product.us_price), "images": list(product.images), "supplyPath": product.supply_path}
    item.mode = "us_only"
    item.applied = False
    db.add(PlacementEvent(placement_id=item.id, action="rollback", mode="us_only"))
    db.commit()
    db.refresh(product)
    after = {"price": str(product.us_price), "images": list(product.images), "supplyPath": product.supply_path}
    return {"applied": False, "unchanged": before == after, "mode": "us_only"}
