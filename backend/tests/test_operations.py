from sqlalchemy import func, select

from app.models import (
    ArkaonEvent,
    ArkaonProposal,
    DesignCandidate,
    LabelAsset,
    LabelUse,
    LicenseContract,
    LicenseGrant,
    Manufacturer,
    Product,
    ProductionPlan,
    SalesCheck,
    Session as LoginSession,
    SimilarityFailure,
    User,
)
from tests.test_platform import auth_headers, ensure_user


def login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_license_rights_stay_unconfirmed_and_block_operations(application, client):
    headers = auth_headers(client)
    handle = "top-gun-sample-bomber"
    db = application.state.sessions()
    product = db.scalars(select(Product).where(Product.handle == handle)).one()
    price = product.us_price
    images = list(product.images or [])
    stock = product.domestic_stock_status
    db.close()
    body = None
    try:
        created = client.post("/api/licenses", headers=headers, json={"title": "검증용 미확정 계약"})
        assert created.status_code == 200, created.text
        body = created.json()
        assert body["status"] == "unspecified"
        assert {item["capability"] for item in body["grants"]} == {"trademark", "manufacture", "oem", "odm", "label", "territory", "channel"}
        assert all(item["state"] == "unconfirmed" and item["effective"] is False for item in body["grants"])
        assert client.post("/api/licenses/activation", headers=headers).status_code == 409
        denied = client.patch(
            f"/api/licenses/{body['id']}/grants/manufacture",
            headers=headers,
            json={"state": "granted", "approverName": "검증", "evidenceRef": "없음", "startsOn": "2026-01-01", "endsOn": "2026-12-31"},
        )
        assert denied.status_code == 409
        assert client.post("/api/design-candidates", headers=headers, json={"title": "검증 기획"}).status_code == 200
        assert client.post("/api/manufacturers", headers=headers, json={"legalName": "검증 생산후보"}).status_code == 200
        plans = [
            client.post("/api/production-plans", headers=headers, json={"supplyPath": path, "stage": "idea"})
            for path in ("finished_import", "licensed_manufacture", "label_application")
        ]
        assert [item.status_code for item in plans] == [200, 200, 200]
        assert len(client.get("/api/production-plans?supplyPath=licensed_manufacture", headers=headers).json()) == 1
        assert client.post("/api/production-orders", headers=headers).status_code == 409
        assert client.patch(f"/api/products/{handle}/supply-path", headers=headers, json={"supplyPath": "licensed_manufacture"}).status_code == 200
        assert client.patch(f"/api/products/{handle}/domestic-sale", headers=headers, json={"status": "approved", "reason": "권한 없는 판매"}).status_code == 409
        assert client.post("/api/labels", headers=headers, json={"kind": "label", "version": "검토", "artworkRef": "도안"}).status_code == 409
        label = client.post("/api/labels", headers=headers, json={"kind": "label", "version": "검토"})
        assert label.status_code == 200
        assert client.post(f"/api/labels/{label.json()['id']}/plans", headers=headers, json={"spec": None, "position": None}).status_code == 200
        assert client.post(f"/api/labels/{label.json()['id']}/approve", headers=headers).status_code == 409
        assert client.post("/api/labels/apply", headers=headers, json={"assetId": label.json()["id"], "productHandle": handle}).status_code == 409
        assert client.post("/api/sales/cart", headers=headers, json={"productHandle": handle, "explicitChoice": False}).status_code == 409
        explicit = client.post("/api/sales/cart", headers=headers, json={"productHandle": handle, "color": "Olive", "size": "M", "explicitChoice": True})
        assert explicit.status_code == 409
        assert client.post("/api/sales/checkout", headers=headers).status_code == 409
        assert client.get(f"/api/sales/channels?handle={handle}", headers=headers).json()["channels"] == []
        checked = client.post("/api/sales/reconfirm", headers=headers, json={"productHandle": handle, "explicitChoice": True})
        assert checked.status_code == 200
        assert checked.json()["purchasable"] is False and checked.json()["domesticPrice"] is None and checked.json()["payment"] is False
        proposal = client.post("/api/arkaon/proposals", headers=headers, json={"summary": "유사도 구간 재검토", "changesLicense": True, "operatorApproved": True, "verified": True})
        assert proposal.json()["applied"] is False
        assert client.post(f"/api/arkaon/proposals/{proposal.json()['id']}/apply", headers=headers).status_code == 409
        assert client.post("/api/arkaon/apply", headers=headers).status_code == 409
        assert client.post("/api/arkaon/events", headers=headers, json={"kind": "impression", "sourceHandle": handle}).json()["applied"] is False
        assert client.post("/api/arkaon/events", headers=headers, json={"kind": "select", "sourceHandle": handle, "similarity": 0.97}).status_code == 200
        failure = client.post("/api/arkaon/failures", headers=headers, json={"sourceHandle": handle, "candidateHandle": handle, "similarity": 1, "note": "같은 해시가 같은 상품을 뜻하지 않음"})
        assert failure.status_code == 200
        metrics = client.get("/api/arkaon/metrics", headers=headers).json()
        assert metrics["selectionRate"] == 1
        assert metrics["conversionRate"] == 0
        assert metrics["lostSales"] is None
        assert metrics["appliedProposals"] == 0
        vision = client.get("/api/arkaon/contract", headers=headers).json()
        assert vision["method"] == "dhash-64" and vision["threshold"] == 0.75 and vision["body"]["connected"] is False
    finally:
        db = application.state.sessions()
        stored = db.scalars(select(Product).where(Product.handle == handle)).one()
        stored.supply_path = "unspecified"
        stored.domestic_sale_status = "pending"
        db.commit()
        assert stored.us_price == price
        assert list(stored.images or []) == images
        assert stored.domestic_stock_status == stock
        assert db.scalar(select(func.count()).select_from(Product)) == 181
        assert db.scalar(select(func.count()).select_from(Product).where(Product.supply_path != "unspecified")) == 0
        assert db.scalar(select(func.count()).select_from(LicenseGrant).where(LicenseGrant.state == "granted")) == 0
        assert db.scalar(select(func.count()).select_from(LabelAsset).where(LabelAsset.status == "approved")) == 0
        if body is not None:
            db.query(LicenseGrant).filter(LicenseGrant.contract_id == body["id"]).delete()
            db.query(LicenseContract).filter(LicenseContract.id == body["id"]).delete()
        db.query(ProductionPlan).delete()
        db.query(DesignCandidate).delete()
        db.query(Manufacturer).delete()
        db.query(LabelUse).delete()
        db.query(LabelAsset).delete()
        db.query(SalesCheck).delete()
        db.query(ArkaonEvent).delete()
        db.query(ArkaonProposal).delete()
        db.query(SimilarityFailure).delete()
        db.commit()
        db.close()


def test_other_roles_cannot_activate_license(application, client):
    db = application.state.sessions()
    ensure_user(db, "staff-ops@example.test", "staff-password-12", "staff")
    ensure_user(db, "vendor-ops@example.test", "vendor-password-12", "vendor")
    db.close()
    staff = login(client, "staff-ops@example.test", "staff-password-12")
    vendor = login(client, "vendor-ops@example.test", "vendor-password-12")
    assert client.get("/api/licenses", headers=staff).status_code == 200
    assert client.post("/api/licenses/activation", headers=staff).status_code == 403
    assert client.post("/api/production-orders", headers=vendor).status_code == 403
    assert client.post("/api/labels/apply", headers=vendor, json={}).status_code == 403
    assert client.get("/api/summary", headers=auth_headers(client)).json()["approvedOrganizations"] == 0
    db = application.state.sessions()
    for email in ("staff-ops@example.test", "vendor-ops@example.test"):
        user = db.scalars(select(User).where(User.email == email)).one()
        db.query(LoginSession).filter(LoginSession.user_id == user.id).delete()
        db.delete(user)
    db.commit()
    db.close()
