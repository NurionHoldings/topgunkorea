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

from app.config import get_settings

get_settings.cache_clear()
