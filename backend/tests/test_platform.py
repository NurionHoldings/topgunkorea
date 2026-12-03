import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.bootstrap import ensure_operator
from app.config import get_settings
from app.main import create_app
from app.models import Inventory, Organization, Product, Session as LoginSession, User
from app.seed import import_catalog
from app.security import hash_password, hash_token


def ensure_user(db, email, password, role, organization_id=None):
    user = db.scalars(select(User).where(User.email == email)).one_or_none()
    if user is None:
        user = User(email=email, role=role)
        db.add(user)
    user.password_hash = hash_password(password)
    user.role = role
    user.organization_id = organization_id
    user.failed_attempts = 0
    user.locked_until = None
    user.active = True
    db.commit()
    return user


@pytest.fixture(scope="session")
def application():
    get_settings.cache_clear()
    command.upgrade(Config("alembic.ini"), "head")
    app = create_app()
    db = app.state.sessions()
    import_catalog(db)
    ensure_operator(db)
    ensure_user(db, os.environ["OPERATOR_EMAIL"].strip().lower(), os.environ["OPERATOR_PASSWORD"], "operator")
    db.close()
    return app


@pytest.fixture
def client(application):
    with TestClient(application) as test_client:
        yield test_client


def auth_headers(client):
    response = client.post("/api/auth/login", json={
        "email": os.environ["OPERATOR_EMAIL"],
        "password": os.environ["OPERATOR_PASSWORD"],
    })
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_catalog_matches_source(application):
    catalog = json.loads((Path(__file__).resolve().parents[2] / "data" / "catalog.json").read_text(encoding="utf-8"))
    db = application.state.sessions()
    rows = db.scalars(select(Product)).all()
    by_handle = {row.handle: row for row in rows}
    assert len(rows) == 181
    assert catalog["rate"]["source"] == "서울외국환중개 매매기준율"
    assert "IMF" not in catalog["rate"]["source"]
    for raw in catalog["products"]:
        stored = by_handle[raw["handle"]]
        assert float(stored.us_price) == raw["price"]
        assert stored.domestic_stock_status == "unknown"
        assert stored.domestic_sale_status == "pending"
    assert db.scalar(select(func.count()).select_from(Organization).where(Organization.status.in_(["approved", "active"]))) == 0
    assert db.scalar(select(func.count()).select_from(Inventory).where(Inventory.quantity.is_not(None))) == 0
    db.close()


def test_anonymous_and_customer_are_blocked(application, client):
    assert client.post("/api/organizations", json={"kind": "dealer", "legalName": "익명"}).status_code == 401
    db = application.state.sessions()
    ensure_user(db, "customer@example.test", "customer-password-12", "customer")
    db.close()
    response = client.post("/api/auth/login", json={"email": "customer@example.test", "password": "customer-password-12"})
    assert response.status_code == 200
    denied = client.get("/api/summary", headers={"Authorization": f"Bearer {response.json()['token']}"})
    assert denied.status_code == 403


def test_unknown_stock_and_us_price_are_protected(client):
    headers = auth_headers(client)
    stock = client.post("/api/inventory/counts", headers=headers, json={"productHandle": "top-gun-sample-bomber", "quantity": 5, "reason": "검증"})
    assert stock.status_code == 409
    price = client.patch("/api/products/top-gun-sample-bomber/us-price", headers=headers)
    assert price.status_code == 409
    summary = client.get("/api/summary", headers=headers).json()
    assert summary["products"] == 181
    assert summary["approvedOrganizations"] == 0
    assert summary["inventoryRows"] == 0


def test_organization_isolation_and_cleanup(application, client):
    headers = auth_headers(client)
    first = client.post("/api/organizations", headers=headers, json={"kind": "dealer", "legalName": "검증 대리점 A", "contactName": "검증"}).json()
    second = client.post("/api/organizations", headers=headers, json={"kind": "regional", "legalName": "검증 총판 B", "contactName": "검증"}).json()
    skipped = client.post(f"/api/organizations/{first['id']}/status", headers=headers, json={"status": "approved", "reason": "순서 건너뛰기"})
    assert skipped.status_code == 409
    db = application.state.sessions()
    ensure_user(db, "dealer-a@example.test", "dealer-password-12", "dealer", first["id"])
    db.close()
    dealer = client.post("/api/auth/login", json={"email": "dealer-a@example.test", "password": "dealer-password-12"})
    dealer_headers = {"Authorization": f"Bearer {dealer.json()['token']}"}
    visible = client.get("/api/organizations", headers=dealer_headers).json()
    assert [item["id"] for item in visible] == [first["id"]]
    hidden = client.get(f"/api/organizations/{second['id']}", headers=dealer_headers)
    assert hidden.status_code == 404
    assert client.delete(f"/api/organizations/{first['id']}", headers=headers).status_code == 200
    assert client.delete(f"/api/organizations/{second['id']}", headers=headers).status_code == 200


def test_session_logout_and_expiry(application, client):
    headers = auth_headers(client)
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    fresh = auth_headers(client)
    db = application.state.sessions()
    token = fresh["Authorization"].removeprefix("Bearer ")
    login = db.scalars(select(LoginSession).where(LoginSession.token_hash == hash_token(token))).one()
    login.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()
    assert client.get("/api/auth/me", headers=fresh).status_code == 401


def test_login_lock(application, client):
    db = application.state.sessions()
    ensure_user(db, "lock@example.test", "correct-password-12", "customer")
    db.close()
    for _ in range(5):
        assert client.post("/api/auth/login", json={"email": "lock@example.test", "password": "wrong-password-12"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "lock@example.test", "password": "correct-password-12"}).status_code == 429


def test_data_survives_new_server(application):
    with TestClient(application) as first:
        headers = auth_headers(first)
        created = first.post("/api/organizations", headers=headers, json={"kind": "vendor", "legalName": "영구저장 검증", "contactName": "검증"}).json()
    application.state.engine.dispose()
    get_settings.cache_clear()
    restarted = create_app()
    with TestClient(restarted) as second:
        headers = auth_headers(second)
        rows = second.get("/api/organizations", headers=headers).json()
        assert any(item["id"] == created["id"] and item["status"] == "submitted" for item in rows)
        assert second.delete(f"/api/organizations/{created['id']}", headers=headers).status_code == 200
        assert second.get("/api/summary", headers=headers).json()["approvedOrganizations"] == 0
    restarted.state.engine.dispose()


def test_rate_sources_stay_separate(client):
    headers = auth_headers(client)
    rejected = client.post("/api/rates", headers=headers, json={
        "usdKrw": 1,
        "asOf": "2026-12-03",
        "source": "IMF 대표환율",
        "reason": "출처 검증",
        "apply": False,
    })
    assert rejected.status_code == 422
    applied = [item for item in client.get("/api/rates", headers=headers).json() if item["applied"]]
    assert applied[0]["usdKrw"] == 1324.7
    assert applied[0]["source"] == "서울외국환중개 매매기준율"
    assert applied[0]["asOf"] == "2026-12-02"


def test_operator_password_is_not_in_source():
    root = Path(__file__).resolve().parents[2]
    for path in root.rglob("*"):
        if path.suffix not in {".py", ".tsx", ".ts", ".yml", ".md", ".example", ".mjs"}:
            continue
        if any(part in {"node_modules", ".next", "out", ".pgdata"} for part in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for line in text.splitlines():
            if line.startswith("OPERATOR_PASSWORD=") and line.strip() != "OPERATOR_PASSWORD=":
                raise AssertionError(path)
