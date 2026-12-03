from sqlalchemy import select

from app.models import Product, WorkRecord
from tests.test_platform import auth_headers, ensure_user


def test_desk_records_survive_a_new_session_and_block_payment(application, client):
    headers = auth_headers(client)
    assert client.get("/api/studio/type-decisions").status_code == 401
    saved = client.post("/api/studio/type-decisions", headers=headers, json={"productId": "top-gun-sample-bomber", "decision": "hold", "note": "이어서 검토"})
    assert saved.status_code == 200 and saved.json()["appliedToRecommender"] is False
    listed = client.get("/api/studio/type-decisions", headers=headers).json()
    assert listed["reviewed"] >= 1 and listed["total"] == 181 and listed["accuracy"] is None
    assert any(item["decision"] == "hold" and item["productId"] == "top-gun-sample-bomber" for item in listed["decisions"])
    blocked = client.post("/api/studio/work-records", headers=headers, json={"kind": "business-input", "subject": "simulator", "payload": {"charged": True}, "actual": True})
    assert blocked.status_code == 409
    recorded = client.post("/api/studio/work-records", headers=headers, json={"kind": "business-input", "subject": "simulator", "payload": {"importUnits": 1, "companyRecord": False}, "actual": False})
    assert recorded.status_code == 200 and recorded.json()["applied"] is False and recorded.json()["actual"] is False
    application.state.sessions.kw["bind"].dispose()
    again = client.get("/api/studio/work-records", headers=headers, params={"kind": "business-input"}).json()
    assert any(item["subject"] == "simulator" and item["actual"] is False for item in again["records"])
    images = client.post("/api/studio/image-checks", headers=headers, json={"productId": "top-gun-sample-bomber", "families": ["bomber", "hat"]})
    assert images.status_code == 200 and images.json()["conflict"] is True and images.json()["visionModelExecuted"] is False
    order = client.post("/api/studio/test-orders", headers=headers, json={"productId": "top-gun-sample-bomber"})
    assert order.status_code == 200 and order.json()["state"] == "draft" and order.json()["charged"] is False
    assert client.post(f"/api/studio/test-orders/{order.json()['id']}/advance", headers=headers, json={"pay": True}).status_code == 409
    moved = client.post(f"/api/studio/test-orders/{order.json()['id']}/advance", headers=headers, json={"pay": False})
    assert moved.json()["state"] == "picked" and moved.json()["charged"] is False and moved.json()["settled"] is False
    db = application.state.sessions()
    ensure_user(db, "desk-staff@example.test", "staff-password-12", "staff")
    stored = db.get(WorkRecord, recorded.json()["id"])
    price = db.scalars(select(Product).where(Product.handle == "top-gun-sample-bomber")).one().us_price
    db.close()
    assert stored.applied is False and price is not None
    staff = client.post("/api/auth/login", json={"email": "desk-staff@example.test", "password": "staff-password-12"})
    staff_headers = {"Authorization": f"Bearer {staff.json()['token']}"}
    assert client.get("/api/studio/type-decisions", headers=staff_headers).status_code == 200
    assert client.post("/api/studio/test-orders", headers=staff_headers, json={"productId": "top-gun-sample-bomber"}).status_code == 403
