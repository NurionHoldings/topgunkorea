import os
import secrets
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))

if not os.environ.get("DATABASE_URL"):
    import pgserver

    data = BACKEND / ".pgdata"
    data.mkdir(exist_ok=True)
    server = pgserver.get_server(str(data))
    os.environ["DATABASE_URL"] = server.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)

os.environ.setdefault("SESSION_SECRET", secrets.token_urlsafe(24))
os.environ.setdefault("OPERATOR_EMAIL", "operator@example.test")
os.environ.setdefault("OPERATOR_PASSWORD", secrets.token_urlsafe(18))

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.bootstrap import ensure_operator
from app.config import get_settings
from app.main import create_app
from app.seed import import_catalog

get_settings.cache_clear()


@pytest.fixture(scope="session")
def application():
    from tests.test_platform import ensure_user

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
