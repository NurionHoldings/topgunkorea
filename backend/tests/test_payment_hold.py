from app.models import Product, WorkRecord
from tests.test_platform import auth_headers


def test_catalog_payment_stays_blocked_and_the_refusal_is_stored(application, client):
    headers = auth_headers(client)
    assert client.post("/api/sales/checkout", headers=headers).status_code == 409
    blocked = client.post("/api/payments/prepare", headers=headers, json={"productHandle": "top-gun-sample-bomber", "clientAmount": 189000})
    assert blocked.status_code == 409 and "금액" in blocked.json()["detail"]
    private = client.post("/api/payments/prepare", headers=headers, json={"productHandle": "top-gun-sample-bomber", "buyerName": "홍길동", "phone": "010", "address": "서울"})
    assert private.status_code == 409 and "개인정보" in private.json()["detail"]
    stock = client.post("/api/payments/prepare", headers=headers, json={"productHandle": "top-gun-sample-bomber", "quantity": 1})
    assert stock.status_code == 409 and "수량" in stock.json()["detail"]
    application.state.sessions.kw["bind"].dispose()
    db = application.state.sessions()
    row = db.query(WorkRecord).filter(WorkRecord.kind == "test-order", WorkRecord.subject == "top-gun-sample-bomber").order_by(WorkRecord.created_at.desc()).first()
    price = db.query(Product).filter(Product.handle == "top-gun-sample-bomber").one().us_price
    db.close()
    assert row is not None and row.actual is False and row.payload["externalCall"] is False and row.payload["moneyMoved"] is False
    assert price is not None
