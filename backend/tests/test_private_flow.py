import hashlib
import io
import shutil
from pathlib import Path

from PIL import Image
from sqlalchemy import select

from app.arkaon_core import commerce_proof, vision_proof
from app.backup import export_backup, restore_backup
from app.models import DomesticProduct, IdentityLock, KoreaAsset, KoreaCollectionLink, Product, ProductMatch, SlotAssignment, StudioNote
from tests.test_platform import auth_headers

ROOT = Path(__file__).resolve().parents[1] / "storage" / "korea"
CATALOG = Path(__file__).resolve().parents[2] / "data" / "catalog.json"


def _png() -> bytes:
    image = Image.new("RGB", (400, 400), "white")
    image.paste((180, 20, 20), (80, 80, 320, 320))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _cleanup(db, remove_files: bool = False):
    ids = [row.id for row in db.scalars(select(DomesticProduct).where(DomesticProduct.sku.in_(["KR-FLOW-A", "KR-FLOW-C"]))).all()]
    if ids:
        db.query(SlotAssignment).filter(SlotAssignment.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(StudioNote).filter(StudioNote.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(ProductMatch).filter(ProductMatch.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(KoreaCollectionLink).filter(KoreaCollectionLink.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(KoreaAsset).filter(KoreaAsset.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(DomesticProduct).filter(DomesticProduct.id.in_(ids)).delete(synchronize_session=False)
    db.query(IdentityLock).delete(synchronize_session=False)
    db.commit()
    if remove_files:
        for sku in ("KR-FLOW-A", "KR-FLOW-C"):
            shutil.rmtree(ROOT / "products" / sku, ignore_errors=True)


def test_health_response_is_not_a_commerce_connection():
    assert commerce_proof({"status": "ok"}) is False
    assert vision_proof({"status": "ok"}) is False
    assert vision_proof({"visionModelExecuted": False, "requestId": "x", "analysis": {}}) is False


def test_private_flow_keeps_public_catalog_and_core_unconnected(application, client):
    headers = auth_headers(client)
    catalog_hash = hashlib.sha256(CATALOG.read_bytes()).hexdigest()
    db = application.state.sessions()
    original = db.scalars(select(Product).where(Product.handle == "top-gun-sample-bomber")).one()
    price, images = original.us_price, list(original.images or [])
    db.close()
    try:
        paired = client.post("/api/studio/drafts", headers=headers, json={
            "title": "시험용 대응 항공점퍼",
            "sku": "KR-FLOW-A",
            "mode": "A",
            "usHandle": "top-gun-sample-bomber",
        })
        assert paired.status_code == 200, paired.text
        assert paired.json()["mode"] == "A" and paired.json()["usPriceCopied"] is False and paired.json()["imagesCopied"] is False
        draft_id = paired.json()["id"]
        own = client.post("/api/studio/drafts", headers=headers, json={"title": "시험용 독자 상품", "sku": "KR-FLOW-C", "mode": "C"})
        assert own.status_code == 200 and own.json()["mode"] == "C"
        payload = _png()
        uploaded = client.post(f"/api/studio/drafts/{draft_id}/photos?role=front", headers=headers, content=payload)
        assert uploaded.status_code == 200, uploaded.text
        original_file = ROOT / "products" / "KR-FLOW-A" / "originals" / uploaded.json()["storageKey"].rsplit("/", 1)[1]
        again = client.post(f"/api/studio/drafts/{draft_id}/photos?role=front", headers=headers, content=payload)
        assert again.json()["duplicate"] is True and original_file.read_bytes() == payload
        assert client.get(f"/api/studio/integrity?domesticProductId={draft_id}", headers=headers).json()["missing"] == 0
        quality = client.get("/api/studio/edit-quality", headers=headers).json()
        assert quality["clothingEditVerified"] is False and quality["reviewedPhotos"] == 0
        first = client.post("/api/studio/slots/sync", headers=headers)
        second = client.post("/api/studio/slots/sync", headers=headers)
        assert first.status_code == 200 and first.json()["slots"] == 233 and first.json()["publicCatalogChanged"] is False
        assert second.json()["created"] == 0 and second.json()["slots"] == 233
        locked = client.post("/api/studio/identity-locks", headers=headers, json={"productHandle": "top-gun-sample-bomber"})
        assert locked.json()["orderCreated"] is False and locked.json()["payment"] is False
        assigned = client.post("/api/studio/assignments", headers=headers, json={
            "slotId": "product:top-gun-sample-bomber",
            "domesticProductId": draft_id,
            "mode": "both",
            "visibility": "private",
        })
        assert assigned.status_code == 200, assigned.text
        assert client.post("/api/studio/assignments", headers=headers, json={
            "slotId": "product:top-gun-sample-bomber",
            "domesticProductId": draft_id,
            "mode": "korea_switch",
            "visibility": "public",
        }).status_code == 409
        approved = client.post(f"/api/studio/assignments/{assigned.json()['id']}/test-approve", headers=headers)
        assert approved.json()["licenseActivated"] is False and approved.json()["publicCatalogChanged"] is False
        assert client.post(f"/api/studio/assignments/{assigned.json()['id']}/publish", headers=headers).status_code == 409
        preview = client.get(f"/api/studio/assignments/{assigned.json()['id']}/preview", headers=headers).json()
        assert preview["viewports"] == ["pc", "mobile"] and preview["after"]["visible"] is False and preview["after"]["salePriceKrw"] is None
        rolled = client.post(f"/api/studio/assignments/{assigned.json()['id']}/rollback", headers=headers)
        assert rolled.json()["mode"] == "us_only" and rolled.json()["publicCatalogChanged"] is False
        db = application.state.sessions()
        lock = db.get(IdentityLock, locked.json()["id"])
        stored = db.scalars(select(Product).where(Product.handle == "top-gun-sample-bomber")).one()
        assert lock.handle == "top-gun-sample-bomber" and lock.title == stored.title
        assert stored.us_price == price and list(stored.images or []) == images
        domestic = db.get(DomesticProduct, draft_id)
        assert domestic.us_price is None and domestic.images == [] and domestic.source_handle is None
        backup = export_backup(db)
        db.close()
        db = application.state.sessions()
        assert db.get(DomesticProduct, draft_id).sku == "KR-FLOW-A"
        _cleanup(db)
        restored = restore_backup(db, backup)
        assert restored["inserted"] > 0
        assert db.get(DomesticProduct, draft_id).sku == "KR-FLOW-A"
        assert original_file.read_bytes() == payload
        db.close()
        report = client.get("/api/arkaon/evaluation", headers=headers).json()
        assert report["dhashAt75"]["threshold"] == 0.75 and report["applied"] is False
        found = client.post("/api/arkaon/discover", headers=headers)
        assert found.status_code == 200
        discovery = found.json()
        assert discovery["connected"] is False and discovery["paidCall"] is False and discovery["productApisImplemented"] is False
        analyze = next(item for item in discovery["evidence"] if str(item.get("url", "")).endswith("/v1/analyze"))
        assert analyze["connected"] is False and analyze.get("status") != 200 and analyze.get("requestId") is None
        ready = client.get("/api/staging/readiness", headers=headers).json()
        assert ready["renderApplied"] is False and ready["paidResourcesCreated"] is False and ready["costApproved"] is False and ready["monthlyEstimateUsd"]["notProvisioned"] is True
        assert client.get("/api/summary", headers=headers).json()["products"] == 181
        assert hashlib.sha256(CATALOG.read_bytes()).hexdigest() == catalog_hash
    finally:
        db = application.state.sessions()
        _cleanup(db, remove_files=True)
        db.close()
