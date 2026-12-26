import hashlib
import json
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.arkaon_core import match_image
from app.korea_store import ROOT, adapter_status, quarantine, save_derived, save_product_original, write_metadata
from app.models import AuditEvent, CatalogSlot, Collection, DomesticProduct, IdentityLock, KoreaAsset, KoreaCollectionLink, Placement, PlacementEvent, Product, ProductMatch, SlotAssignment, StudioNote, User, WorkRecord
from app.security import audit, get_db, require_user
from app.studio_classify import families, propose_collections
from app.studio_edit import prepare

router = APIRouter(prefix="/api/studio")
SKU = re.compile(r"KR-[A-Z0-9-]{3,32}")
SHOTS = {"front", "back", "side", "patch", "material", "label", "worn"}
MODES = {"us_only", "both", "korea_first", "korea_switch"}
WORK_KINDS = {"readiness", "business-input", "image-check", "test-order"}
ORDER_STATES = ("draft", "picked", "packed", "handed")


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    sku: str
    color: str | None = None
    material: str | None = None
    supplyPath: str = "licensed_manufacture"
    mode: str = "B"
    usHandle: str | None = None


class DraftPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = None
    color: str | None = None
    material: str | None = None
    description: str | None = None


class WorkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str
    subject: str
    payload: dict
    actual: bool = False


class ImageCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    productId: str
    families: list[str]


class TestOrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    productId: str


class AdvanceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pay: bool = False


class TypeDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    productId: str
    decision: str
    note: str = ""


class JudgmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    otherHandle: str
    judgment: str
    note: str = ""


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    products: list[DraftIn]


class CollectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    handles: list[str]


class PairIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usHandle: str


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str


class ModeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: str
    usHandle: str | None = None


def _sku(value: str) -> str:
    sku = value.strip().upper()
    if not SKU.fullmatch(sku):
        raise HTTPException(status_code=422, detail="국내 상품 식별번호는 KR-로 시작하는 별도 번호여야 합니다.")
    return sku


def _draft(db: Session, draft_id: str) -> DomesticProduct:
    item = db.get(DomesticProduct, draft_id)
    if item is None:
        raise HTTPException(status_code=404, detail="국내 상품 초안이 없습니다.")
    return item


def _metadata(item: DomesticProduct) -> None:
    if not item.sku:
        return
    write_metadata(item.sku, {
        "sku": item.sku,
        "title": item.title,
        "color": item.color,
        "material": item.material,
        "salePriceKrw": None,
        "stock": "unknown",
        "public": False,
    })


def _create(body: DraftIn, db: Session) -> DomesticProduct:
    if body.supplyPath not in {"licensed_manufacture", "label_application", "oem", "odm"}:
        raise HTTPException(status_code=422, detail="국내 생산 구분이 올바르지 않습니다.")
    if body.mode not in {"A", "B", "C"}:
        raise HTTPException(status_code=422, detail="등록 방식은 A, B, C 중 하나여야 합니다.")
    sku = _sku(body.sku)
    if db.scalars(select(DomesticProduct).where(DomesticProduct.sku == sku)).first():
        raise HTTPException(status_code=409, detail="같은 국내 상품 식별번호가 있습니다.")
    paired = None
    if body.mode == "A":
        if not body.usHandle:
            raise HTTPException(status_code=422, detail="오리지널 대응 등록에는 미국 상품을 선택해야 합니다.")
        paired = db.scalars(select(Product).where(Product.handle == body.usHandle)).one_or_none()
        if paired is None:
            raise HTTPException(status_code=404, detail="미국 오리지널 상품이 없습니다.")
    item = DomesticProduct(
        title=body.title.strip(),
        supply_path=body.supplyPath,
        sku=sku,
        color=body.color,
        material=body.material,
        studio_status="draft",
        registration_mode=body.mode,
        paired_product_id=paired.id if paired else None,
        us_price=None,
        images=[],
        source_handle=None,
        sale_price_krw=None,
    )
    db.add(item)
    db.flush()
    if paired is not None:
        db.add(ProductMatch(us_product_id=paired.id, domestic_product_id=item.id, status="proposed", basis="operator"))
    if body.mode == "C":
        db.add(StudioNote(domestic_product_id=item.id, kind="independent", note="미국 본사에 없는 국내 기획 상품 초안입니다.", applied=False))
    _metadata(item)
    return item


@router.post("/drafts")
def create_draft(body: DraftIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = _create(body, db)
    audit(db, "studio-draft", "허용", "국내 상품 초안만 저장했습니다. 가격과 재고는 만들지 않습니다.", user, after={"sku": item.sku})
    db.commit()
    return {"id": item.id, "sku": item.sku, "mode": item.registration_mode, "public": False, "salePriceKrw": None, "usPriceCopied": False, "imagesCopied": False, "stock": "unknown"}


@router.post("/batches")
def create_batch(body: BatchIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if not body.products or len(body.products) > 20:
        raise HTTPException(status_code=422, detail="한 번에 1개에서 20개까지 등록합니다.")
    created = [_create(item, db) for item in body.products]
    audit(db, "studio-batch", "허용", "여러 국내 상품 초안을 저장했습니다. 공개하지 않습니다.", user, after={"count": len(created)})
    db.commit()
    return {"ids": [item.id for item in created], "public": False}


@router.patch("/drafts/{draft_id}")
def update_draft(draft_id: str, body: DraftPatch, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = _draft(db, draft_id)
    if body.title is not None:
        item.title = body.title.strip()
    if body.color is not None:
        item.color = body.color
    if body.material is not None:
        item.material = body.material
    if body.description is not None:
        item.description = body.description
    _metadata(item)
    audit(db, "studio-draft", "허용", "초안 설명을 수정했습니다. 판매가와 재고는 변경하지 않습니다.", user)
    db.commit()
    return {"id": item.id, "salePriceKrw": None, "stock": "unknown", "public": False}


@router.get("/drafts/{draft_id}")
def read_draft(draft_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.read"))):
    item = _draft(db, draft_id)
    present = set(db.scalars(select(KoreaAsset.role).where(KoreaAsset.domestic_product_id == item.id, KoreaAsset.kind == "original")).all())
    missing = [role for role in ("front", "back", "side", "patch", "material", "label", "worn") if role not in present]
    return {
        "id": item.id,
        "sku": item.sku,
        "title": item.title,
        "shots": f"{7 - len(missing)}/7",
        "missing": missing,
        "public": False,
        "license": "미확정",
        "salePriceKrw": None,
        "stock": "unknown",
    }


@router.post("/drafts/{draft_id}/photos")
async def upload_photo(draft_id: str, request: Request, role: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if role not in SHOTS:
        raise HTTPException(status_code=422, detail="촬영 구분은 정면, 후면, 측면, 패치, 소재, 라벨, 착용 중 하나여야 합니다.")
    item = _draft(db, draft_id)
    if not item.sku:
        raise HTTPException(status_code=422, detail="국내 상품 식별번호를 먼저 저장합니다.")
    expected = request.headers.get("x-sku")
    if expected and expected.strip().upper() != item.sku:
        audit(db, "studio-photo", "거부", "식별번호와 사진의 연결이 달라 저장하지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="식별번호와 사진의 연결이 달라 저장하지 않습니다.")
    data = await request.body()
    digest = hashlib.sha256(data).hexdigest() if data else ""
    other = db.scalars(select(KoreaAsset).where(KoreaAsset.sha256 == digest, KoreaAsset.domestic_product_id != item.id)).first() if digest else None
    if other is not None:
        raise HTTPException(status_code=409, detail="다른 국내 상품에 연결된 사진입니다.")
    try:
        edited = prepare(data)
        stored = save_product_original(item.sku, data)
    except ValueError as exc:
        key = quarantine(data or b"empty")
        db.add(StudioNote(domestic_product_id=item.id, kind="edit_failure", note=str(exc), applied=False))
        audit(db, "studio-photo", "거부", str(exc), user)
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not edited["colorSampleUnchanged"]:
        db.add(StudioNote(domestic_product_id=item.id, kind="edit_failure", note="편집 결과가 중심 색을 바꿔 파생 이미지를 폐기합니다.", applied=False))
        audit(db, "studio-photo", "거부", "색이 바뀌는 편집은 저장하지 않습니다. 원본은 보존합니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="색이 바뀌는 편집은 저장하지 않습니다. 원본은 보존합니다.")
    name = f"{role}-{stored['sha256'][:12]}.webp"
    processed = save_derived(item.sku, "processed", name, edited["webp"])
    thumbnail = save_derived(item.sku, "thumbnails", name, edited["thumbnail"])
    detail = save_derived(item.sku, "details", name, edited["detail"])
    if not stored["duplicate"]:
        db.add(KoreaAsset(domestic_product_id=item.id, role=role, kind="original", sha256=stored["sha256"], storage_key=stored["storageKey"], byte_size=stored["byteSize"], optimized=False))
    for kind, key, blob in (("processed", processed, edited["webp"]), ("thumbnail", thumbnail, edited["thumbnail"]), ("detail", detail, edited["detail"])):
        db.add(KoreaAsset(domestic_product_id=item.id, role=role, kind=kind, sha256=hashlib.sha256(blob).hexdigest(), storage_key=key, byte_size=len(blob), optimized=True))
    audit(db, "studio-photo", "허용", "원본을 보존하고 파생 이미지만 만들었습니다. 공개하지 않습니다.", user, after={"role": role})
    db.commit()
    return {
        "duplicate": stored["duplicate"],
        "storageKey": stored["storageKey"],
        "processedKey": processed,
        "thumbnailKey": thumbnail,
        "backgroundRemoved": edited["backgroundRemoved"],
        "backgroundMethod": edited["backgroundMethod"],
        "colorSampleUnchanged": True,
        "imageModel": False,
        "public": False,
    }


@router.post("/drafts/{draft_id}/classify")
def classify_draft(draft_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = _draft(db, draft_id)
    proposal = propose_collections(item.title, item.color, item.material)
    db.query(KoreaCollectionLink).filter(KoreaCollectionLink.domestic_product_id == item.id, KoreaCollectionLink.confidence == "proposed").delete()
    links = []
    for handle in proposal["handles"]:
        collection = db.scalars(select(Collection).where(Collection.handle == handle)).one_or_none()
        if collection is None:
            continue
        db.add(KoreaCollectionLink(domestic_product_id=item.id, collection_id=collection.id, confidence="proposed", reason=" ".join(proposal["reasons"])))
        links.append(handle)
    audit(db, "studio-classify", "허용", "분류는 상품명 규칙의 제안입니다. 이미지 분류 완료로 기록하지 않습니다.", user)
    db.commit()
    return {**proposal, "handles": links, "applied": False, "public": False}


@router.post("/drafts/{draft_id}/collections")
def correct_collections(draft_id: str, body: CollectionIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = _draft(db, draft_id)
    if not body.handles:
        raise HTTPException(status_code=422, detail="컬렉션을 하나 이상 지정합니다.")
    db.query(KoreaCollectionLink).filter(KoreaCollectionLink.domestic_product_id == item.id).delete()
    saved = []
    for handle in body.handles:
        collection = db.scalars(select(Collection).where(Collection.handle == handle)).one_or_none()
        if collection is None:
            raise HTTPException(status_code=404, detail="컬렉션이 없습니다.")
        db.add(KoreaCollectionLink(domestic_product_id=item.id, collection_id=collection.id, confidence="operator", reason="운영자가 분류를 수정했습니다."))
        saved.append(handle)
    db.add(StudioNote(domestic_product_id=item.id, kind="classification_correction", note=",".join(saved), applied=False))
    audit(db, "studio-classify", "허용", "운영자 수정은 학습 기록만 남기고 자동 적용하지 않습니다.", user)
    db.commit()
    return {"handles": saved, "applied": False, "imageClassificationComplete": False}


@router.post("/drafts/{draft_id}/match-proposals")
def match_proposals(draft_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = _draft(db, draft_id)
    found = families(item.title)
    proposals = []
    if found:
        for product in db.scalars(select(Product).order_by(Product.handle)).all():
            other = families(f"{product.title} {product.product_type or ''}")
            if not other or found.isdisjoint(other):
                continue
            link = ProductMatch(us_product_id=product.id, domestic_product_id=item.id, status="proposed", basis="catalog-text")
            db.add(link)
            db.flush()
            proposals.append({"id": link.id, "handle": product.handle, "customerVisible": False})
            if len(proposals) == 4:
                break
    independent = not proposals
    if independent:
        db.add(StudioNote(domestic_product_id=item.id, kind="independent", note="대응 상품이 없어 독립 상품 초안으로 남습니다.", applied=False))
    audit(db, "studio-match", "허용", "매칭은 제안입니다. 공개 페이지에 올리지 않습니다.", user)
    db.commit()
    return {"proposals": proposals, "independent": independent, "imageModel": False, "customerVisible": False}


@router.post("/drafts/{draft_id}/index-match")
def index_match(draft_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = _draft(db, draft_id)
    asset = db.scalars(select(KoreaAsset).where(KoreaAsset.domestic_product_id == item.id, KoreaAsset.kind == "original", KoreaAsset.role == "front")).first()
    if asset is None:
        raise HTTPException(status_code=422, detail="정면 사진이 없으면 인덱스와 비교하지 않습니다.")
    path = ROOT / asset.storage_key.removeprefix("korea/")
    result = dict(match_image(item.title, path.read_bytes()))
    photos = db.scalars(select(KoreaAsset).where(KoreaAsset.domestic_product_id == item.id)).all()
    result["imageTypeChecked"] = False
    result["imageTypeAgreement"] = "미확인" if len(photos) > 1 else "비교할 사진이 한 장입니다."
    if not result["visionModelExecuted"]:
        db.add(StudioNote(domestic_product_id=item.id, kind="analysis_failure", note=result["reason"], applied=False))
    audit(db, "studio-index", "허용" if result["visionModelExecuted"] else "거부", result["reason"], user)
    db.commit()
    return result


def image_type_agreement(families: list[str]) -> dict:
    names = [item for item in families if item]
    if len(names) < 2:
        return {"imageTypeChecked": False, "agreement": "미확인", "conflict": None, "appliedToRecommender": False, "visionModelExecuted": False, "accuracy": None}
    conflict = len(set(names)) > 1
    return {
        "imageTypeChecked": True,
        "agreement": "불일치" if conflict else "일치",
        "conflict": conflict,
        "families": sorted(set(names)),
        "appliedToRecommender": False,
        "visionModelExecuted": False,
        "accuracy": None,
    }


def _work_view(row: WorkRecord) -> dict:
    return {"id": row.id, "kind": row.kind, "subject": row.subject, "payload": row.payload, "actual": row.actual, "applied": False, "at": row.created_at.isoformat()}


@router.get("/type-decisions")
def list_type_decisions(db: Session = Depends(get_db), user: User = Depends(require_user("production.read"))):
    events = db.scalars(select(AuditEvent).where(AuditEvent.action == "type-review").order_by(AuditEvent.at.desc())).all()
    latest: dict[str, dict] = {}
    for event in events:
        after = event.after or {}
        product_id = after.get("productId")
        if product_id and product_id not in latest:
            latest[str(product_id)] = {"productId": product_id, "decision": after.get("decision"), "at": event.at.isoformat(), "appliedToRecommender": False}
    total = db.scalar(select(func.count()).select_from(Product)) or 0
    pending = db.scalars(select(Product).order_by(Product.title)).all()
    nxt = next((item.handle for item in pending if item.handle not in latest), None)
    return {"reviewed": len(latest), "total": total, "accuracy": None, "appliedToRecommender": False, "nextProductId": nxt, "decisions": list(latest.values())}


@router.get("/taxonomy-review")
def taxonomy_review(user: User = Depends(require_user("production.read"))):
    path = Path(__file__).resolve().parents[3] / "data" / "type-review-v2.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="검토 자료가 없습니다.")
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        "counts": payload.get("counts"),
        "rows": payload.get("rows") or [],
        "accuracy": None,
        "appliedToRecommender": False,
        "operator": user.role,
    }


@router.post("/work-records")
def save_work(body: WorkIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.kind not in WORK_KINDS:
        raise HTTPException(status_code=422, detail="기록 구분이 올바르지 않습니다.")
    if any(body.payload.get(name) for name in ("charged", "settled", "createOrder", "activateLicense", "labelApplied", "approved")):
        audit(db, "work-record", "거부", "승인, 발주, 결제, 정산은 기록으로 실행하지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="승인, 발주, 결제, 정산은 기록으로 실행하지 않습니다.")
    row = WorkRecord(kind=body.kind, subject=body.subject, payload=body.payload, actual=body.actual, applied=False)
    db.add(row)
    audit(db, "work-record", "허용", "입력값을 기록했습니다. 공개 카탈로그와 추천 엔진은 바꾸지 않습니다.", user, after={"kind": body.kind, "subject": body.subject, "actual": body.actual, "applied": False})
    db.commit()
    return _work_view(row)


@router.get("/work-records")
def list_work(kind: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.read"))):
    if kind not in WORK_KINDS:
        raise HTTPException(status_code=422, detail="기록 구분이 올바르지 않습니다.")
    rows = db.scalars(select(WorkRecord).where(WorkRecord.kind == kind).order_by(WorkRecord.created_at.desc())).all()
    latest: dict[str, dict] = {}
    for row in rows:
        if row.subject not in latest:
            latest[row.subject] = _work_view(row)
    return {"kind": kind, "records": list(latest.values())}


@router.post("/image-checks")
def image_check(body: ImageCheckIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    product = db.scalars(select(Product).where(Product.handle == body.productId)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    result = image_type_agreement(body.families)
    row = WorkRecord(kind="image-check", subject=product.handle, payload=result, actual=False, applied=False)
    db.add(row)
    audit(db, "image-check", "허용", "저장된 사진 유형만 비교했습니다. 모델을 다시 실행하지 않습니다.", user, after={"productId": product.handle, "conflict": result["conflict"]})
    db.commit()
    return {**result, "recorded": True, "source": "submitted-families"}


@router.post("/test-orders")
def create_test_order(body: TestOrderIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    product = db.scalars(select(Product).where(Product.handle == body.productId)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    payload = {"state": "draft", "charged": False, "settled": False, "shipped": False}
    row = WorkRecord(kind="test-order", subject=product.handle, payload=payload, actual=False, applied=False)
    db.add(row)
    db.flush()
    audit(db, "test-order", "허용", "시험 주문만 만들었습니다. 결제와 정산은 없습니다.", user, after={"id": row.id, "charged": False})
    db.commit()
    return {"id": row.id, **payload, "actual": False}


@router.post("/test-orders/{order_id}/advance")
def advance_test_order(order_id: str, body: AdvanceIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    row = db.get(WorkRecord, order_id)
    if row is None or row.kind != "test-order":
        raise HTTPException(status_code=404, detail="시험 주문이 없습니다.")
    if body.pay:
        audit(db, "test-order", "거부", "시험 흐름에서는 결제하지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="시험 흐름에서는 결제하지 않습니다.")
    current = str((row.payload or {}).get("state") or "draft")
    if current not in ORDER_STATES:
        current = "draft"
    index = ORDER_STATES.index(current)
    nxt = ORDER_STATES[min(index + 1, len(ORDER_STATES) - 1)]
    payload = {"state": nxt, "charged": False, "settled": False, "shipped": nxt == "handed"}
    row.payload = payload
    row.actual = False
    row.applied = False
    audit(db, "test-order", "허용", "시험 상태만 옮겼습니다. 결제와 정산은 없습니다.", user, after={"id": row.id, "state": nxt, "charged": False})
    db.commit()
    return {"id": row.id, **payload, "actual": False}


@router.post("/type-decisions")
def type_decision(body: TypeDecisionIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.decision not in {"approve", "edit", "hold", "reject"}:
        raise HTTPException(status_code=422, detail="승인, 수정, 보류, 거절만 기록합니다.")
    product = db.scalars(select(Product).where(Product.handle == body.productId)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    audit(db, "type-review", "허용", body.note or "유형 검토를 기록했습니다.", user, after={"productId": product.handle, "decision": body.decision, "appliedToRecommender": False})
    db.commit()
    return {"recorded": True, "appliedToRecommender": False, "accuracy": None, "catalogChanged": False}


@router.post("/drafts/{draft_id}/judgments")
def judge_draft(draft_id: str, body: JudgmentIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    allowed = {"same-product", "color-variant", "similar-design", "different-type"}
    if body.judgment not in allowed:
        raise HTTPException(status_code=422, detail="사람 검토 구분이 올바르지 않습니다.")
    item = _draft(db, draft_id)
    db.add(StudioNote(domestic_product_id=item.id, kind="human_judgment", note=f"{body.judgment}:{body.otherHandle}:{body.note}", applied=False))
    audit(db, "studio-judgment", "허용", "사람 검토는 저장만 하고 자동 적용하지 않습니다.", user)
    db.commit()
    return {"recorded": True, "applied": False, "accuracy": None, "humanLabeled": True}


@router.post("/drafts/{draft_id}/matches")
def create_typed_match(draft_id: str, body: PairIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = _draft(db, draft_id)
    product = db.scalars(select(Product).where(Product.handle == body.usHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="미국 오리지널 상품이 없습니다.")
    left = families(item.title)
    right = families(f"{product.title} {product.product_type or ''}")
    if left and right and left.isdisjoint(right):
        audit(db, "studio-match", "거부", "상품 유형이 달라 대체 매칭으로 연결하지 않습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="상품 유형이 달라 대체 매칭으로 연결하지 않습니다.")
    link = ProductMatch(us_product_id=product.id, domestic_product_id=item.id, status="proposed", basis="operator")
    db.add(link)
    db.commit()
    return {"id": link.id, "status": "proposed", "customerVisible": False}


@router.post("/matches/{match_id}/decision")
def decide_match(match_id: str, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.decision not in {"accept", "reject"}:
        raise HTTPException(status_code=422, detail="승인 또는 거절만 기록합니다.")
    link = db.get(ProductMatch, match_id)
    if link is None:
        raise HTTPException(status_code=404, detail="매칭이 없습니다.")
    link.status = "operator_accepted" if body.decision == "accept" else "rejected"
    if body.decision == "reject":
        db.add(StudioNote(domestic_product_id=link.domestic_product_id, kind="match_rejection", note=link.id, applied=False))
    audit(db, "studio-match", "허용", "운영자 판단은 공개 전환이 아닙니다.", user, after={"decision": body.decision})
    db.commit()
    return {"status": link.status, "customerVisible": False, "public": False, "learningApplied": False}


@router.get("/drafts/{draft_id}/preview")
def preview_draft(draft_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.read"))):
    item = _draft(db, draft_id)
    link = db.scalars(select(ProductMatch).where(ProductMatch.domestic_product_id == item.id)).first()
    original = db.get(Product, link.us_product_id) if link else None
    images = db.scalars(select(KoreaAsset).where(KoreaAsset.domestic_product_id == item.id, KoreaAsset.kind == "processed")).all()
    return {
        "publicCatalogChanged": False,
        "viewports": ["pc", "mobile"],
        "before": {
            "source": "usa-original",
            "handle": original.handle if original else None,
            "title": original.title if original else None,
            "imageCount": len(original.images or []) if original else 0,
        },
        "after": {
            "source": "korea-draft",
            "sku": item.sku,
            "title": item.title,
            "salePriceKrw": None,
            "stock": "unknown",
            "imageCount": len(images),
            "visible": False,
        },
    }


@router.post("/drafts/{draft_id}/placements")
def draft_placement(draft_id: str, body: ModeIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.mode not in MODES:
        raise HTTPException(status_code=422, detail="노출 방식이 올바르지 않습니다.")
    item = _draft(db, draft_id)
    product = None
    if body.usHandle:
        product = db.scalars(select(Product).where(Product.handle == body.usHandle)).one_or_none()
    if product is None:
        link = db.scalars(select(ProductMatch).where(ProductMatch.domestic_product_id == item.id)).first()
        product = db.get(Product, link.us_product_id) if link else None
    if product is None:
        raise HTTPException(status_code=422, detail="배치할 미국 오리지널 상품이 없습니다.")
    placed = Placement(us_product_id=product.id, domestic_product_id=item.id, mode=body.mode, status="draft", applied=False)
    db.add(placed)
    db.flush()
    db.add(PlacementEvent(placement_id=placed.id, action="draft", mode=body.mode))
    audit(db, "studio-placement", "허용", "배치 초안만 만들었습니다.", user)
    db.commit()
    return {"id": placed.id, "applied": False, "customerVisible": False}


@router.get("/storage")
def storage(user: User = Depends(require_user("production.read"))):
    return adapter_status()


@router.get("/core")
def studio_core(db: Session = Depends(get_db), user: User = Depends(require_user("arkaon.read"))):
    return {
        "connected": False,
        "manualRegistration": True,
        "learningApplied": False,
        "apis": {"analyze": "미연결", "classify": "미연결", "edit": "미연결", "match": "미연결", "layout": "미연결"},
        "notes": db.scalar(select(func.count()).select_from(StudioNote)) or 0,
    }


class LockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    productHandle: str


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slotId: str
    domesticProductId: str
    mode: str
    visibility: str = "private"


def _ensure_slots(db: Session) -> int:
    created = 0
    wanted = [(f"product:{row.handle}", "product", row.handle) for row in db.scalars(select(Product)).all()]
    wanted += [(f"collection:{row.handle}", "collection", row.handle) for row in db.scalars(select(Collection)).all()]
    wanted += [("home:stage", "home", "stage"), ("home:new", "home", "new"), ("home:mosaic", "home", "mosaic")]
    for slot_id, area, handle in wanted:
        if db.get(CatalogSlot, slot_id) is None:
            db.add(CatalogSlot(id=slot_id, area=area, ref_handle=handle))
            created += 1
    db.flush()
    return created


@router.post("/slots/sync")
def sync_slots(db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    created = _ensure_slots(db)
    total = db.scalar(select(func.count()).select_from(CatalogSlot)) or 0
    audit(db, "slots", "허용", "배치 위치만 기록했습니다. 공개 홈페이지 파일은 바꾸지 않습니다.", user)
    db.commit()
    return {"created": created, "slots": total, "publicCatalogChanged": False}


@router.post("/identity-locks")
def lock_identity(body: LockIn, db: Session = Depends(get_db), user: User = Depends(require_user("sales.read"))):
    product = db.scalars(select(Product).where(Product.handle == body.productHandle)).one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="상품이 없습니다.")
    item = IdentityLock(product_id=product.id, handle=product.handle, title=product.title)
    db.add(item)
    audit(db, "identity-lock", "허용", "이미 선택된 상품 식별정보를 고정했습니다. 주문은 만들지 않습니다.", user)
    db.commit()
    return {"id": item.id, "handle": item.handle, "title": item.title, "orderCreated": False, "payment": False}


@router.post("/assignments")
def assign_slot(body: AssignIn, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    if body.visibility != "private":
        audit(db, "slot-assign", "거부", "공개 홈페이지 배치는 시험 승인과 별도로 막혀 있습니다.", user)
        db.commit()
        raise HTTPException(status_code=409, detail="공개 홈페이지에는 시험 상품을 올리지 않습니다.")
    if body.mode not in MODES:
        raise HTTPException(status_code=422, detail="노출 방식이 올바르지 않습니다.")
    _ensure_slots(db)
    slot = db.get(CatalogSlot, body.slotId)
    domestic = db.get(DomesticProduct, body.domesticProductId)
    if slot is None or domestic is None:
        raise HTTPException(status_code=404, detail="배치 위치 또는 국내 상품이 없습니다.")
    version = (db.scalar(select(func.max(SlotAssignment.version)).where(SlotAssignment.slot_id == slot.id)) or 0) + 1
    item = SlotAssignment(slot_id=slot.id, domestic_product_id=domestic.id, mode=body.mode, visibility="private", status="test_draft", version=version)
    db.add(item)
    audit(db, "slot-assign", "허용", "비공개 배치 초안만 저장했습니다.", user)
    db.commit()
    return {"id": item.id, "visibility": "private", "publicCatalogChanged": False}


@router.post("/assignments/{assignment_id}/test-approve")
def test_approve(assignment_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = db.get(SlotAssignment, assignment_id)
    if item is None:
        raise HTTPException(status_code=404, detail="배치 초안이 없습니다.")
    item.status = "test_accepted"
    item.visibility = "private"
    audit(db, "slot-assign", "허용", "시험 승인만 기록했습니다. 라이선스와 공개 게시는 열지 않습니다.", user)
    db.commit()
    return {"status": "test_accepted", "visibility": "private", "licenseActivated": False, "publicCatalogChanged": False}


@router.post("/assignments/{assignment_id}/publish")
def publish_assignment(assignment_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    audit(db, "slot-assign", "거부", "공개 홈페이지 반영은 보류입니다.", user, after={"id": assignment_id})
    db.commit()
    raise HTTPException(status_code=409, detail="공개 홈페이지 반영은 보류입니다.")


@router.post("/assignments/{assignment_id}/rollback")
def rollback_assignment(assignment_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.write"))):
    item = db.get(SlotAssignment, assignment_id)
    if item is None:
        raise HTTPException(status_code=404, detail="배치 초안이 없습니다.")
    version = (db.scalar(select(func.max(SlotAssignment.version)).where(SlotAssignment.slot_id == item.slot_id)) or 0) + 1
    restored = SlotAssignment(slot_id=item.slot_id, domestic_product_id=None, mode="us_only", visibility="private", status="rolled_back", version=version)
    db.add(restored)
    audit(db, "slot-assign", "허용", "배치를 미국 오리지널 유지로 되돌렸습니다. 고정된 상품 식별정보는 바꾸지 않습니다.", user)
    db.commit()
    return {"mode": "us_only", "publicCatalogChanged": False}


@router.get("/assignments/{assignment_id}/preview")
def assignment_preview(assignment_id: str, db: Session = Depends(get_db), user: User = Depends(require_user("production.read"))):
    item = db.get(SlotAssignment, assignment_id)
    if item is None:
        raise HTTPException(status_code=404, detail="배치 초안이 없습니다.")
    slot = db.get(CatalogSlot, item.slot_id)
    domestic = db.get(DomesticProduct, item.domestic_product_id) if item.domestic_product_id else None
    original = db.scalars(select(Product).where(Product.handle == slot.ref_handle)).one_or_none() if slot and slot.area == "product" else None
    return {
        "slotId": item.slot_id,
        "viewports": ["pc", "mobile"],
        "before": {"source": "usa-original", "handle": original.handle if original else slot.ref_handle if slot else None},
        "after": {"source": "korea-draft", "sku": domestic.sku if domestic else None, "visible": False, "salePriceKrw": None, "stock": "unknown"},
        "publicCatalogChanged": False,
    }


@router.get("/integrity")
def integrity(domesticProductId: str = "", db: Session = Depends(get_db), user: User = Depends(require_user("production.read"))):
    missing = 0
    blocked = 0
    query = select(KoreaAsset)
    if domesticProductId:
        query = query.where(KoreaAsset.domestic_product_id == domesticProductId)
    for asset in db.scalars(query).all():
        key = asset.storage_key
        if key.startswith("catalog/") or key.startswith("public/"):
            blocked += 1
            continue
        relative = key.removeprefix("korea/")
        path = (ROOT / relative).resolve()
        if ROOT.resolve() not in path.parents or not path.is_file():
            missing += 1
    return {"missing": missing, "blocked": blocked, "public": False}


@router.get("/edit-quality")
def edit_quality(user: User = Depends(require_user("production.read"))):
    return {
        "clothingEditVerified": False,
        "reviewedPhotos": 0,
        "targetPhotos": 35,
        "categories": ["검은색 항공점퍼", "흰색 티셔츠", "가죽재킷", "자수·패치", "모자", "착용 사진", "라벨"],
        "reason": "사용 권한이 확인된 실제 의류 사진이 없습니다. 합성 이미지 시험만으로 편집 완료로 보지 않습니다.",
    }
