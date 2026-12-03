from sqlalchemy import func, select

from app.arkaon_core import probe_core
from app.config import get_settings
from app.models import DomesticProduct, Inventory, InventoryMovement, Product, Warehouse
from tests.test_platform import auth_headers


def test_vision_evaluation_and_core_stay_unproven(application, client, monkeypatch):
    headers = auth_headers(client)
    report = client.get("/api/arkaon/evaluation", headers=headers)
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["recorded"] is True
    assert body["pairs"] >= 100
    assert body["evaluationPairs"] > 0
    assert body["applied"] is False
    assert body["coreConnected"] is False
    assert body["dhashAt75"]["threshold"] == 0.75
    core = client.get("/api/arkaon/core", headers=headers).json()
    assert core["connected"] is False and core["evidence"] is None
    monkeypatch.setenv("ARKAON_CORE_URL", "http://127.0.0.1:9")
    get_settings.cache_clear()
    try:
        failed = probe_core()
        assert failed["connected"] is False
        assert failed["evidence"]["error"]
    finally:
        monkeypatch.delenv("ARKAON_CORE_URL", raising=False)
        get_settings.cache_clear()
    assert client.get("/api/arkaon/platforms/other-shop", headers=headers).status_code == 403
    own = client.get("/api/arkaon/platforms/topgunkorea", headers=headers).json()
    assert own["prices"] is None and own["customers"] is None
    ready = client.get("/api/staging/readiness", headers=headers).json()
    assert ready["renderApplied"] is False and ready["paidResourcesCreated"] is False and ready["productionDeploy"] is False


def test_domestic_identity_and_stock_resolve_do_not_sell(application, client):
    headers = auth_headers(client)
    handle = "top-gun-sample-bomber"
    db = application.state.sessions()
    product = db.scalars(select(Product).where(Product.handle == handle)).one()
    price = product.us_price
    images = list(product.images or [])
    db.close()
    denied = client.post("/api/domestic-products", headers=headers, json={
        "title": "검증 국내 식별",
        "supplyPath": "licensed_manufacture",
        "sourceHandle": handle,
        "usPrice": 10,
    })
    assert denied.status_code == 409
    created = client.post("/api/domestic-products", headers=headers, json={"title": "검증 국내 식별", "supplyPath": "oem"})
    assert created.status_code == 200, created.text
    assert created.json()["usPrice"] is None and created.json()["sourceHandle"] is None
    assert client.post("/api/production-orders", headers=headers).status_code == 409
    quiet = client.post("/api/sales/resolve", headers=headers, json={"productHandle": handle, "explicitChoice": False})
    assert quiet.json()["orderCandidate"] is False and quiet.json()["payment"] is False
    assert client.post("/api/inventory/confirm", headers=headers, json={
        "productHandle": handle,
        "warehouseName": "검증 창고",
        "quantity": 1,
        "reason": "전환 흐름 검증",
        "observed": True,
    }).status_code == 200
    found = client.post("/api/sales/resolve", headers=headers, json={"productHandle": handle, "explicitChoice": True, "size": "M"})
    assert found.status_code == 200, found.text
    assert found.json()["sameProduct"][0]["name"] == "검증 창고"
    assert found.json()["otherChannels"] == []
    assert found.json()["orderCandidate"] is False and found.json()["payment"] is False
    assert client.post("/api/sales/checkout", headers=headers).status_code == 409
    db = application.state.sessions()
    stored = db.scalars(select(Product).where(Product.handle == handle)).one()
    stored.domestic_stock_status = "unknown"
    stored.supply_path = "unspecified"
    stored.domestic_sale_status = "pending"
    db.query(InventoryMovement).filter(InventoryMovement.product_id == stored.id).delete()
    db.query(Inventory).filter(Inventory.product_id == stored.id).delete()
    db.query(Warehouse).filter(Warehouse.name == "검증 창고").delete()
    db.query(DomesticProduct).delete()
    db.commit()
    assert stored.us_price == price
    assert list(stored.images or []) == images
    assert db.scalar(select(func.count()).select_from(Product)) == 181
    assert db.scalar(select(func.count()).select_from(Product).where(Product.supply_path != "unspecified")) == 0
    db.close()
