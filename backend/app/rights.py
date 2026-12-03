from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LicenseGrant

CAPABILITIES = ("trademark", "manufacture", "oem", "odm", "label", "territory", "channel")


def as_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    return value


def license_allows(db: Session, capability: str, today: date | None = None) -> bool:
    today = today or datetime.now(timezone.utc).date()
    grants = db.scalars(select(LicenseGrant).where(LicenseGrant.capability == capability)).all()
    for grant in grants:
        start = as_date(grant.starts_on)
        end = as_date(grant.ends_on)
        if grant.state != "granted" or not grant.approver_name or not grant.evidence_ref or start is None or end is None:
            continue
        if start <= today <= end:
            return True
    return False
