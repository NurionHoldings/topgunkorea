import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import pyotp
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

FACTORY = None

from app.config import get_settings
from app.models import AuditEvent, User


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def audit(db: Session, action: str, result: str, reason: str, user: User | None = None, organization_id: str | None = None, before=None, after=None):
    db.add(AuditEvent(
        actor_id=user.id if user else None,
        actor_role=user.role if user else None,
        organization_id=organization_id or (user.organization_id if user else None),
        action=action,
        result=result,
        reason=reason,
        before=before,
        after=after,
    ))


PERMISSIONS = {
    "operator": {"catalog.read", "sale.approve", "inventory.read", "inventory.write", "rate.read", "rate.write", "org.approve", "org.read", "audit.read", "license.read", "license.write", "production.read", "production.write", "label.read", "label.write", "sales.read", "sales.write", "arkaon.read", "arkaon.write"},
    "staff": {"catalog.read", "inventory.read", "rate.read", "org.read", "audit.read", "license.read", "production.read", "label.read", "sales.read", "arkaon.read"},
    "regional": {"catalog.read", "inventory.read", "inventory.write", "audit.read", "org.read"},
    "dealer": {"catalog.read", "inventory.read", "org.read"},
    "vendor": {"catalog.read", "org.read"},
    "customer": set(),
}


def allowed(user: User, permission: str) -> bool:
    return permission in PERMISSIONS.get(user.role, set())


def session_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=get_settings().session_hours)


def totp_matches(secret: str | None, code: str | None) -> bool:
    if not secret:
        return True
    if not code:
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def require_user(permission: str | None = None):
    def dependency(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
        if not authorization or not authorization.startswith("Bearer "):
            audit(db, "api", "거부", "인증 세션이 없습니다.")
            db.commit()
            raise HTTPException(status_code=401, detail="인증 세션이 없습니다.")
        from app.models import Session as LoginSession

        token_hash = hash_token(authorization.removeprefix("Bearer ").strip())
        login = db.query(LoginSession).filter(LoginSession.token_hash == token_hash).one_or_none()
        now = datetime.now(timezone.utc)
        if login is None or login.revoked_at is not None or login.expires_at <= now:
            audit(db, "api", "거부", "세션이 만료되었거나 로그아웃되었습니다.")
            db.commit()
            raise HTTPException(status_code=401, detail="세션이 만료되었거나 로그아웃되었습니다.")
        user = db.get(User, login.user_id)
        if user is None or not user.active:
            audit(db, "api", "거부", "사용할 수 없는 계정입니다.")
            db.commit()
            raise HTTPException(status_code=401, detail="사용할 수 없는 계정입니다.")
        if permission and not allowed(user, permission):
            audit(db, permission, "거부", "이 역할에는 해당 권한이 없습니다.", user)
            db.commit()
            raise HTTPException(status_code=403, detail="이 역할에는 해당 권한이 없습니다.")
        if permission and login.purpose != "full":
            audit(db, permission, "거부", "초기 비밀번호 변경과 다중인증이 끝나지 않았습니다.", user)
            db.commit()
            raise HTTPException(status_code=403, detail="초기 비밀번호 변경과 다중인증을 마친 뒤에 데이터를 변경할 수 있습니다.")
        return user

    return dependency


def set_factory(factory):
    global FACTORY
    FACTORY = factory


def get_db():
    if FACTORY is None:
        raise RuntimeError("데이터베이스 세션이 연결되지 않았습니다.")
    db = FACTORY()
    try:
        yield db
    finally:
        db.close()
