from pathlib import Path

from sqlalchemy import func, select

from app.models import DomesticProduct, KoreaAsset, KoreaCollectionLink, Placement, PlacementEvent, Product, ProductMatch, SlotAssignment, StudioNote
from tests.test_platform import auth_headers


def test_korea_store_and_switch_do_not_replace_originals(application, client):
    headers = auth_headers(client)
    handle = "top-gun-sample-bomber"
    db = application.state.sessions()
    product = db.scalars(select(Product).where(Product.handle == handle)).one()
    price = product.us_price
    images = list(product.images or [])
    db.close()
    created = client.post("/api/domestic-products", headers=headers, json={"title": "검증용 국내 식별", "supplyPath": "licensed_manufacture"})
    assert created.status_code == 200, created.text
    domestic_id = created.json()["id"]
    payload = b"korea-production-photo-not-a-us-catalog-image"
    uploaded = client.post(f"/api/korea-assets?role=front&domesticProductId={domestic_id}", headers=headers, content=payload)
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["storageKey"].startswith("korea/")
    assert body["public"] is False and body["optimized"] is False
    stored = Path(__file__).resolve().parents[1] / "storage" / "korea" / body["storageKey"].split("/", 1)[1]
    assert stored.is_file() and stored.read_bytes() == payload
    again = client.post(f"/api/korea-assets?role=front&domesticProductId={domestic_id}", headers=headers, content=payload)
    assert again.json()["duplicate"] is True
    classified = client.post(f"/api/korea-products/{domestic_id}/classify", headers=headers)
    assert classified.status_code == 200
    assert classified.json()["review"] is True and classified.json()["applied"] is False
    matched = client.post("/api/matches", headers=headers, json={"usHandle": handle, "domesticProductId": domestic_id, "basis": "operator"})
    assert matched.status_code == 200 and matched.json()["customerVisible"] is False
    assert client.post(f"/api/matches/{matched.json()['id']}/approve", headers=headers).status_code == 409
    placement_id = None
    for mode in ("us_only", "both", "korea_first", "korea_switch"):
        placed = client.post("/api/placements", headers=headers, json={"usHandle": handle, "domesticProductId": domestic_id, "mode": mode})
        assert placed.status_code == 200, placed.text
        assert placed.json()["applied"] is False and placed.json()["customerVisible"] is False
        placement_id = placed.json()["id"]
        assert client.post(f"/api/placements/{placement_id}/apply", headers=headers).status_code == 409
    rolled = client.post(f"/api/placements/{placement_id}/rollback", headers=headers)
    assert rolled.status_code == 200 and rolled.json()["unchanged"] is True and rolled.json()["mode"] == "us_only"
    db = application.state.sessions()
    try:
        stored_product = db.scalars(select(Product).where(Product.handle == handle)).one()
        assert stored_product.us_price == price
        assert list(stored_product.images or []) == images
        assert stored_product.supply_path == "unspecified"
        assert db.scalar(select(func.count()).select_from(Product)) == 181
        assert db.scalar(select(func.count()).select_from(Product).where(Product.supply_path != "unspecified")) == 0
        db.query(SlotAssignment).delete()
        db.query(StudioNote).delete()
        db.query(PlacementEvent).delete()
        db.query(Placement).delete()
        db.query(ProductMatch).delete()
        db.query(KoreaCollectionLink).delete()
        db.query(KoreaAsset).delete()
        db.query(DomesticProduct).delete()
        db.commit()
    finally:
        db.close()
    stored.unlink(missing_ok=True)
