from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings, normalize_database_url


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None):
    database_url = normalize_database_url(url or get_settings().database_url)
    if not database_url:
        raise RuntimeError("DATABASE_URL이 없습니다.")
    return create_engine(database_url, pool_pre_ping=True)


def make_session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
