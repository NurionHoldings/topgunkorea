import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.config import get_settings
from app.models import Product, WorkRecord
from tests.test_platform import auth_headers, ensure_user


class _Stub(BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        _Stub.seen.append({"path": self.path, "host": self.headers.get("Host"), "platform": self.headers.get("X-Platform-Id"), "body": body})
        if self.path.endswith("/cancel"):
            payload = {"externalCall": False, "moneyMoved": False, "endpoint": None, "status": "PARTIALLY_REFUNDED"}
            request_id = "cancel-1"
        else:
            request_id = "req-local-1"
            payload = {
                "engine": "arkaon-commerce-intelligence",
                "version": "v1",
                "requestId": request_id,
                "platformId": self.headers.get("X-Platform-Id"),
                "externalCall": False,
                "scriptRequested": False,
                "moneyMoved": False,
                "realSettlement": False,
                "ledger": "test",
                "status": "PAYMENT_READY",
                "mchtTrdNo": body["mchtTrdNo"],
                "duplicate": False,
                "officialCompatibilityConfirmed": False,
                "checkout": {
                    "mchtTrdNo": body["mchtTrdNo"],
                    "method": "card",
                    "plainAmount": body["amount"],
                    "currency": body["currency"],
                    "trdDt": "20261203",
                    "trdTm": "120000",
                    "pktHash": "test-hash",
                },
            }
        data = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Request-Id", request_id)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        return


@pytest.fixture(autouse=True)
def _clear_cached_settings():
    yield
    get_settings.cache_clear()


def _ready(monkeypatch, url=""):
    monkeypatch.setenv("ARKAON_CORE_URL", url)
    monkeypatch.setenv("ARKAON_PLATFORM_ID", "topgunkorea")
    monkeypatch.setenv("ARKAON_PLATFORM_KEY", "platform-test-key")
    monkeypatch.setenv("HECTO_MCHT_ID", "test-merchant")
    monkeypatch.setenv("HECTO_ENCRYPTION_KEY", "unit-test-aes-key-32-bytes!!!!!!")
    monkeypatch.setenv("HECTO_HASH_KEY", "unit-test-hash-key")
    get_settings.cache_clear()


def test_public_payment_routes_do_not_invent_a_payload(monkeypatch, client, application):
    headers = auth_headers(client)
    _ready(monkeypatch, "")
    assert client.post("/api/payments/test-cart", headers=headers, json={"sku": "top-gun-sample-bomber", "quantity": 1}).status_code == 404
    saved = client.post("/api/payments/test-cart", headers=headers, json={"sku": "TGK-TEST-PG", "option": "RED/L", "quantity": 2})
    assert saved.status_code == 200 and saved.json()["amount"] == 20000 and saved.json()["actual"] is False
    mismatch = client.post("/api/payments/test-checkout", headers=headers, json={"clientRequestId": "bad-amount", "clientAmount": 10000, "currency": "KRW"})
    assert mismatch.status_code == 409 and "금액" in mismatch.json()["detail"]
    foreign = client.post("/api/payments/test-checkout", headers=headers, json={"clientRequestId": "usd", "clientAmount": 20000, "currency": "USD"})
    assert foreign.status_code == 409 and "KRW" in foreign.json()["detail"]
    missing = client.post("/api/payments/test-checkout", headers=headers, json={"clientRequestId": "none", "clientAmount": 20000, "currency": "KRW"})
    assert missing.status_code == 409 and "주소" in missing.json()["detail"]
    _ready(monkeypatch, "https://tbnpg.settlebank.co.kr")
    blocked = client.post("/api/payments/test-checkout", headers=headers, json={"clientRequestId": "blocked", "clientAmount": 20000, "currency": "KRW"})
    assert blocked.status_code == 409 and "보류" in blocked.json()["detail"]
    assert client.get("/api/payments/readiness").status_code == 401
    assert client.get("/api/studio/taxonomy-review").status_code == 401
    application.state.sessions.kw["bind"].dispose()
    db = application.state.sessions()
    price = db.query(Product).filter(Product.handle == "top-gun-sample-bomber").one().us_price
    db.close()
    assert price is not None


def test_local_checkout_stops_before_the_payment_window(monkeypatch, client, application):
    headers = auth_headers(client)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Stub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    _ready(monkeypatch, f"http://{host}:{port}")
    _Stub.seen.clear()
    client.post("/api/payments/test-cart", headers=headers, json={"sku": "TGK-TEST-PG", "option": "TEST/M", "quantity": 1})
    trade = f"once-{os.urandom(4).hex()}"
    first = client.post("/api/payments/test-checkout", headers=headers, json={"clientRequestId": trade, "clientAmount": 10000, "currency": "KRW"})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["duplicate"] is False and body["externalCall"] is False and body["moneyMoved"] is False
    assert body["mchtTrdNo"].startswith("TGKTEST") and body["requestId"] == "req-local-1"
    assert body["officialCompatibilityConfirmed"] is False
    assert _Stub.seen[0]["platform"] == "topgunkorea"
    assert _Stub.seen[0]["path"] == "/v1/commerce/payments/checkout"
    assert "settlebank" not in _Stub.seen[0]["host"]
    server.shutdown()
    again = client.post("/api/payments/test-checkout", headers=headers, json={"clientRequestId": trade, "clientAmount": 10000, "currency": "KRW"})
    assert again.status_code == 200 and again.json()["duplicate"] is True and again.json()["mchtTrdNo"] == body["mchtTrdNo"]
    server2 = ThreadingHTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=server2.serve_forever, daemon=True).start()
    _ready(monkeypatch, f"http://{server2.server_address[0]}:{server2.server_address[1]}")
    partial = client.post("/api/payments/test-cancel", headers=headers, json={"mchtTrdNo": body["mchtTrdNo"], "amount": 4000})
    assert partial.status_code == 200 and partial.json()["externalCall"] is False and partial.json()["refunded"] == 4000
    over = client.post("/api/payments/test-cancel", headers=headers, json={"mchtTrdNo": body["mchtTrdNo"], "amount": 7000})
    assert over.status_code == 409 and "금액" in over.json()["detail"]
    done = client.post("/api/payments/test-cancel", headers=headers, json={"mchtTrdNo": body["mchtTrdNo"], "amount": 6000})
    assert done.status_code == 200 and done.json()["status"] == "REFUNDED"
    readiness = client.get("/api/payments/readiness", headers=headers)
    assert readiness.json()["connectionApproved"] is False and readiness.json()["externalCallBlocked"] is True
    assert "unit-test-hash-key" not in readiness.text and "unit-test-aes-key" not in readiness.text
    staff_db = application.state.sessions()
    ensure_user(staff_db, "pay-staff@example.test", "staff-password-12", "staff")
    staff_db.close()
    staff = client.post("/api/auth/login", json={"email": "pay-staff@example.test", "password": "staff-password-12"})
    staff_headers = {"Authorization": f"Bearer {staff.json()['token']}"}
    assert client.post("/api/payments/test-checkout", headers=staff_headers, json={"clientRequestId": "staff", "clientAmount": 10000, "currency": "KRW"}).status_code == 403
    review = client.get("/api/studio/taxonomy-review", headers=headers)
    assert review.status_code == 200 and review.json()["accuracy"] is None and "needs_review" in json.dumps(review.json()["counts"])
    application.state.sessions.kw["bind"].dispose()
    db = application.state.sessions()
    row = db.query(WorkRecord).filter(WorkRecord.kind == "test-trade", WorkRecord.subject == trade).order_by(WorkRecord.created_at.desc()).first()
    text = json.dumps(row.payload)
    db.close()
    server2.shutdown()
    assert row.actual is False and "platform-test-key" not in text and "unit-test-hash-key" not in text
