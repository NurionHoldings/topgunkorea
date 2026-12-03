import os
from concurrent.futures import ThreadPoolExecutor

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.backup import export_backup, restore_backup
from app.config import normalize_database_url
from app.models import Inventory, InventoryMovement, Product, Session as LoginSession, User, Warehouse
from tests.test_platform import auth_headers, ensure_user


def test_database_url_accepts_render_scheme():
    converted = normalize_database_url("postgres://user:secret@host:5432/topgunkorea")
    assert converted.startswith("postgresql+psycopg://")
    assert normalize_database_url(converted) == converted


def test_health_reports_database_without_secrets(client):
    payload = client.get("/api/health").json()
    assert payload["ok"] is True
    assert payload["payment"] is False
    assert payload["database"] == "connected"
    assert "password" not in payload


def test_forged_session_and_foreign_origin_are_rejected(client):
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer forged-token"}).status_code == 401
    rejected = client.post("/api/auth/login", headers={"Origin": "https://evil.example"}, json={
        "email": os.environ["OPERATOR_EMAIL"],
        "password": os.environ["OPERATOR_PASSWORD"],
    })
    assert rejected.status_code == 403


def test_setup_session_cannot_change_data_until_mfa(application, client):
    db = application.state.sessions()
    ensure_user(db, "enroll@example.test", "initial-password-12", "operator")
    user = db.scalars(select(User).where(User.email == "enroll@example.test")).one()
    user.must_change_password = True
    user.mfa_required = True
    user.mfa_confirmed = False
    db.commit()
    db.close()
    login = client.post("/api/auth/login", json={"email": "enroll@example.test", "password": "initial-password-12"})
    assert login.status_code == 200
    assert login.json()["purpose"] == "setup"
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    assert client.post("/api/organizations", headers=headers, json={"kind": "dealer", "legalName": "초기설정"}).status_code == 403
    changed = client.post("/api/auth/password", headers=headers, json={"current": "initial-password-12", "next": "changed-password-12"})
    assert changed.status_code == 200
    setup = client.post("/api/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200
    code = pyotp.TOTP(setup.json()["secret"]).now()
    confirmed = client.post("/api/auth/mfa/confirm", headers=headers, json={"code": code})
    assert confirmed.status_code == 200
    assert len(confirmed.json()["recoveryCodes"]) == 8
    assert client.get("/api/summary", headers=headers).json()["products"] == 181
    client.post("/api/auth/logout", headers=headers)
    recovery = confirmed.json()["recoveryCodes"][0]
    recovered = client.post("/api/auth/login", json={"email": "enroll@example.test", "password": "changed-password-12", "recoveryCode": recovery})
    assert recovered.status_code == 200
    assert client.post("/api/auth/login", json={"email": "enroll@example.test", "password": "changed-password-12", "recoveryCode": recovery}).status_code == 401
    db = application.state.sessions()
    user = db.scalars(select(User).where(User.email == "enroll@example.test")).one()
    db.query(LoginSession).filter(LoginSession.user_id == user.id).delete()
    from app.models import RecoveryCode
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
    db.delete(user)
    db.commit()
    db.close()


def test_trial_organization_cannot_become_approved(application, client):
    headers = auth_headers(client)
    created = client.post("/api/organizations", headers=headers, json={"kind": "vendor", "legalName": "검증 입점", "contactName": "검증"}).json()
    assert created["dataClass"] == "trial"
    assert client.post(f"/api/organizations/{created['id']}/status", headers=headers, json={"status": "reviewing", "reason": "심사 시작"}).status_code == 200
    denied = client.post(f"/api/organizations/{created['id']}/status", headers=headers, json={"status": "approved", "reason": "승인 시도"})
    assert denied.status_code == 409
    member = client.post(f"/api/organizations/{created['id']}/members", headers=headers, json={
        "email": "vendor-trial@example.test",
        "password": "vendor-password-12",
        "role": "operator",
    })
    assert member.status_code == 403
    allowed = client.post(f"/api/organizations/{created['id']}/members", headers=headers, json={
        "email": "vendor-trial@example.test",
        "password": "vendor-password-12",
        "role": "vendor",
    })
    assert allowed.status_code == 200
    vendor = client.post("/api/auth/login", json={"email": "vendor-trial@example.test", "password": "vendor-password-12"})
    vendor_headers = {"Authorization": f"Bearer {vendor.json()['token']}"}
    assert client.patch("/api/products/top-gun-sample-bomber/domestic-sale", headers=vendor_headers, json={"status": "approved", "reason": "권한 상승"}).status_code == 403
    db = application.state.sessions()
    item_user = db.scalars(select(User).where(User.email == "vendor-trial@example.test")).one()
    db.query(LoginSession).filter(LoginSession.user_id == item_user.id).delete()
    db.delete(item_user)
    from app.models import Organization
    item = db.get(Organization, created["id"])
    item.status = "submitted"
    db.commit()
    db.close()
    assert client.delete(f"/api/organizations/{created['id']}", headers=headers).status_code == 200


def test_sale_change_is_reversible_and_rate_history_is_kept(application, client):
    headers = auth_headers(client)
    handle = "top-gun-sample-bomber"
    try:
        assert client.patch(f"/api/products/{handle}/domestic-sale", headers=headers, json={"status": "approved", "reason": "판매 승인 검증"}).status_code == 200
        assert client.patch(f"/api/products/{handle}/domestic-sale", headers=headers, json={"status": "pending", "reason": "판매 승인 취소"}).status_code == 200
        before = client.get("/api/rates", headers=headers).json()
        added = client.post("/api/rates", headers=headers, json={
            "usdKrw": 1324.7,
            "asOf": "2026-12-02",
            "source": "서울외국환중개 매매기준율",
            "publisher": "이력 검증",
            "reason": "이력 추가",
            "apply": False,
        })
        assert added.status_code == 200
        after = client.get("/api/rates", headers=headers).json()
        assert len(after) == len(before) + 1
        applied = [item for item in after if item["applied"]]
        assert applied[0]["usdKrw"] == 1324.7
        assert applied[0]["source"] == "서울외국환중개 매매기준율"
    finally:
        db = application.state.sessions()
        product = db.scalars(select(Product).where(Product.handle == handle)).one()
        product.domestic_sale_status = "pending"
        db.commit()
        db.close()


def test_confirmed_stock_conflicts_and_returns_to_unknown(application):
    handle = "top-gun-sample-bomber"
    with TestClient(application) as client:
        headers = auth_headers(client)
        assert client.post("/api/inventory/confirm", headers=headers, json={
            "productHandle": handle,
            "warehouseName": "검증 실사",
            "quantity": 5,
            "reason": "실사 검증",
            "observed": False,
        }).status_code == 409
        assert client.post("/api/inventory/confirm", headers=headers, json={
            "productHandle": handle,
            "warehouseName": "검증 실사",
            "quantity": 5,
            "reason": "실사 검증",
            "observed": True,
        }).status_code == 200

        def move(_):
            with TestClient(application) as worker:
                response = worker.post("/api/inventory/movements", headers=auth_headers(worker), json={
                    "productHandle": handle,
                    "delta": 1,
                    "expected": 5,
                    "reason": "동시 입고",
                })
                return response.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(move, range(2)))
        assert codes == [200, 409]
    db = application.state.sessions()
    product = db.scalars(select(Product).where(Product.handle == handle)).one()
    product.domestic_stock_status = "unknown"
    product_id = product.id
    db.query(InventoryMovement).filter(InventoryMovement.product_id == product_id).delete()
    db.query(Inventory).filter(Inventory.product_id == product_id).delete()
    db.query(Warehouse).filter(Warehouse.name == "검증 실사").delete()
    db.commit()
    assert db.scalar(select(Product.domestic_stock_status).where(Product.handle == handle)) == "unknown"
    db.close()


def test_audit_records_cannot_be_changed(application, client):
    assert client.post("/api/audit", headers=auth_headers(client), json={"reason": "변경"}).status_code == 405
    db = application.state.sessions()
    with pytest.raises(Exception):
        db.execute(text("UPDATE audit_events SET reason = 'changed'"))
        db.commit()
    db.rollback()
    db.close()


def test_backup_restores_missing_trial_organization(application):
    with TestClient(application) as client:
        headers = auth_headers(client)
        created = client.post("/api/organizations", headers=headers, json={"kind": "dealer", "legalName": "백업 검증", "contactName": "검증"}).json()
        db = application.state.sessions()
        payload = export_backup(db)
        db.close()
        assert client.delete(f"/api/organizations/{created['id']}", headers=headers).status_code == 200
        db = application.state.sessions()
        restore_backup(db, payload)
        from app.models import Organization
        restored = db.get(Organization, created["id"])
        assert restored is not None
        assert restored.status == "submitted"
        assert restored.data_class == "trial"
        db.close()
        assert client.delete(f"/api/organizations/{created['id']}", headers=headers).status_code == 200
        assert client.get("/api/summary", headers=headers).json()["approvedOrganizations"] == 0
