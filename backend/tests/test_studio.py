import io
import shutil
from pathlib import Path

from PIL import Image
from sqlalchemy import func, select

from app.models import DomesticProduct, KoreaAsset, KoreaCollectionLink, Placement, PlacementEvent, Product, ProductMatch, StudioNote
from tests.test_platform import auth_headers

ROOT = Path(__file__).resolve().parents[1] / "storage" / "korea"


def _png() -> bytes:
    image = Image.new("RGB", (400, 400), "white")
    image.paste((180, 20, 20), (80, 80, 320, 320))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _cleanup(db, skus: list[str]):
    ids = [row.id for row in db.scalars(select(DomesticProduct).where(DomesticProduct.sku.in_(skus))).all()]
    if ids:
        db.query(StudioNote).filter(StudioNote.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        placement_ids = [row.id for row in db.scalars(select(Placement).where(Placement.domestic_product_id.in_(ids))).all()]
        if placement_ids:
            db.query(PlacementEvent).filter(PlacementEvent.placement_id.in_(placement_ids)).delete(synchronize_session=False)
        db.query(Placement).filter(Placement.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(ProductMatch).filter(ProductMatch.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(KoreaCollectionLink).filter(KoreaCollectionLink.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(KoreaAsset).filter(KoreaAsset.domestic_product_id.in_(ids)).delete(synchronize_session=False)
        db.query(DomesticProduct).filter(DomesticProduct.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    for sku in skus:
        shutil.rmtree(ROOT / "products" / sku, ignore_errors=True)
    shutil.rmtree(ROOT / "quarantine", ignore_errors=True)


def test_studio_edits_photos_without_publishing(application, client):
    headers = auth_headers(client)
    skus = ["KR-STUDIO-A", "KR-STUDIO-B", "KR-STUDIO-HAT"]
    db = application.state.sessions()
    original = db.scalars(select(Product).where(Product.handle == "top-gun-sample-bomber")).one()
    price, images = original.us_price, list(original.images or [])
    db.close()
    try:
        denied = client.post("/api/studio/drafts", headers=headers, json={"title": "가격 포함", "sku": "KR-STUDIO-A", "salePriceKrw": 189000})
        assert denied.status_code == 422
        created = client.post("/api/studio/drafts", headers=headers, json={"title": "시험용 남성 항공점퍼", "sku": "KR-STUDIO-A", "color": "레드"})
        assert created.status_code == 200, created.text
        assert created.json()["salePriceKrw"] is None and created.json()["public"] is False
        draft_id = created.json()["id"]
        batch = client.post("/api/studio/batches", headers=headers, json={"products": [
            {"title": "시험용 후드", "sku": "KR-STUDIO-B"},
            {"title": "시험용 모자", "sku": "KR-STUDIO-HAT"},
        ]})
        assert batch.status_code == 200 and batch.json()["public"] is False
        hat_id = batch.json()["ids"][1]
        payload = _png()
        uploaded = client.post(f"/api/studio/drafts/{draft_id}/photos?role=front", headers=headers, content=payload)
        assert uploaded.status_code == 200, uploaded.text
        body = uploaded.json()
        assert body["public"] is False and body["colorSampleUnchanged"] is True and body["imageModel"] is False
        assert body["storageKey"].startswith("korea/products/KR-STUDIO-A/originals/")
        original_file = ROOT / "products" / "KR-STUDIO-A" / "originals" / body["storageKey"].rsplit("/", 1)[1]
        assert original_file.read_bytes() == payload
        processed = ROOT / body["processedKey"].replace("korea/", "", 1)
        thumb = ROOT / body["thumbnailKey"].replace("korea/", "", 1)
        assert processed.is_file() and thumb.is_file()
        decoded = Image.open(processed).convert("RGB")
        center = decoded.getpixel((decoded.width // 2, decoded.height // 2))
        assert all(abs(channel - expected) <= 12 for channel, expected in zip(center, (180, 20, 20)))
        again = client.post(f"/api/studio/drafts/{draft_id}/photos?role=front", headers=headers, content=payload)
        assert again.status_code == 200 and again.json()["duplicate"] is True
        assert original_file.read_bytes() == payload
        assert client.post(f"/api/studio/drafts/{draft_id}/photos?role=side", headers={**headers, "x-sku": "KR-OTHER"}, content=payload).status_code == 409
        assert client.post(f"/api/studio/drafts/{hat_id}/photos?role=front", headers=headers, content=payload).status_code == 409
        tiny = io.BytesIO()
        Image.new("RGB", (32, 32), "white").save(tiny, format="PNG")
        rejected = client.post(f"/api/studio/drafts/{draft_id}/photos?role=back", headers=headers, content=tiny.getvalue())
        assert rejected.status_code == 422
        assert original_file.read_bytes() == payload
        checklist = client.get(f"/api/studio/drafts/{draft_id}", headers=headers).json()
        assert checklist["shots"] == "1/7" and checklist["license"] == "미확정"
        classified = client.post(f"/api/studio/drafts/{draft_id}/classify", headers=headers)
        assert classified.status_code == 200, classified.text
        assert classified.json()["imageClassificationComplete"] is False and classified.json()["accuracy"] is None
        assert "bomber-jackets" in classified.json()["handles"]
        corrected = client.post(f"/api/studio/drafts/{draft_id}/collections", headers=headers, json={"handles": ["hats"]})
        assert corrected.json()["applied"] is False and corrected.json()["imageClassificationComplete"] is False
        blocked = client.post(f"/api/studio/drafts/{hat_id}/matches", headers=headers, json={"usHandle": "top-gun-sample-bomber"})
        assert blocked.status_code == 409
        proposed = client.post(f"/api/studio/drafts/{draft_id}/match-proposals", headers=headers)
        assert proposed.status_code == 200 and proposed.json()["customerVisible"] is False and proposed.json()["imageModel"] is False
        indexed = client.post(f"/api/studio/drafts/{draft_id}/index-match", headers=headers)
        assert indexed.status_code == 200, indexed.text
        index_body = indexed.json()
        assert index_body["published"] is False and index_body["material"] == "미확인" and index_body["origin"] == "미확인"
        assert index_body["imageTypeChecked"] is False
        assert index_body["purchasable"] is False and index_body["licenseProof"] is False and index_body["sameProduct"] is False
        if not index_body["visionModelExecuted"]:
            assert index_body["manualRegistration"] is True and index_body["proposals"] == []
        decision = client.post("/api/studio/type-decisions", headers=headers, json={"productId": "top-gun-sample-bomber", "decision": "hold", "note": "사람 확인 전입니다."})
        assert decision.status_code == 200 and decision.json()["appliedToRecommender"] is False and decision.json()["accuracy"] is None
        judged = client.post(f"/api/studio/drafts/{draft_id}/judgments", headers=headers, json={
            "otherHandle": "top-gun-sample-bomber", "judgment": "similar-design", "note": "사람이 유사 디자인으로 보았습니다.",
        })
        assert judged.status_code == 200 and judged.json()["accuracy"] is None and judged.json()["applied"] is False
        decision = client.post(f"/api/studio/matches/{proposed.json()['proposals'][0]['id']}/decision", headers=headers, json={"decision": "reject"})
        assert decision.json()["public"] is False and decision.json()["learningApplied"] is False
        preview = client.get(f"/api/studio/drafts/{draft_id}/preview", headers=headers).json()
        assert preview["publicCatalogChanged"] is False and preview["after"]["salePriceKrw"] is None and preview["after"]["visible"] is False
        assert preview["viewports"] == ["pc", "mobile"]
        placed = client.post(f"/api/studio/drafts/{draft_id}/placements", headers=headers, json={"mode": "both", "usHandle": "top-gun-sample-bomber"})
        assert placed.json()["applied"] is False
        assert client.post(f"/api/placements/{placed.json()['id']}/apply", headers=headers).status_code == 409
        storage = client.get("/api/studio/storage", headers=headers).json()
        assert storage["paidResourcesCreated"] is False and storage["name"] == "local"
        core = client.get("/api/studio/core", headers=headers).json()
        assert core["connected"] is False and core["manualRegistration"] is True and core["learningApplied"] is False
        summary = client.get("/api/summary", headers=headers).json()
        assert summary["products"] == 181 and summary["collections"] == 49
        db = application.state.sessions()
        stored = db.scalars(select(Product).where(Product.handle == "top-gun-sample-bomber")).one()
        assert stored.us_price == price and list(stored.images or []) == images and stored.supply_path == "unspecified"
        assert db.scalar(select(func.count()).select_from(Product).where(Product.supply_path != "unspecified")) == 0
        db.close()
    finally:
        db = application.state.sessions()
        _cleanup(db, skus)
        db.close()
