from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import User
from app.security import hash_password


def ensure_operator(db: Session) -> None:
    settings = get_settings()
    if not settings.operator_email or not settings.operator_password:
        return
    if len(settings.operator_password) < 12:
        raise RuntimeError("운영자 비밀번호는 12자 이상이어야 합니다.")
    email = settings.operator_email.strip().lower()
    user = db.scalars(select(User).where(User.email == email)).one_or_none()
    if user is None:
        db.add(User(
            email=email,
            password_hash=hash_password(settings.operator_password),
            role="operator",
            must_change_password=True,
            mfa_required=True,
            mfa_confirmed=False,
            totp_secret=None,
        ))
        db.commit()
